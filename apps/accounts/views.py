import hashlib
import secrets

from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.views import LoginView, PasswordResetConfirmView, PasswordResetView
from django.urls import reverse_lazy
from django.core.cache import cache
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.decorators import method_decorator
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from apps.contactrequests.models import ContactRequest
from apps.core.models import AuditLog
from apps.core.ratelimit import client_ip, over_limit, rate_limit, record
from apps.listings.models import InvalidTransition, Listing

from .decorators import account_required
from .forms import AccountLoginForm, AccountPasswordResetForm, SignupForm, SingleFieldSetPasswordForm
from .models import Profile

User = get_user_model()
LOGIN_FAILS, LOGIN_WINDOW = 5, 15 * 60
SIGNUP_HOURLY = 5


def _user_key(username):
    return "acct-user:" + hashlib.sha256(username.strip().lower().encode()).hexdigest()[:24]


def for_agents(request):
    return render(request, "accounts/for_agents.html", {"page_title": "List your property for rent in Zimbabwe", "meta_description": "Owners and agents: list rooms, cottages, flats and houses for free on ZimKhaya and get requests from people looking to rent."})


@never_cache
@rate_limit("signup-try", 20, 3600)
@require_http_methods(["GET", "POST"])
def signup(request):
    if request.user.is_authenticated and hasattr(request.user, "profile") and not request.user.is_staff:
        return redirect("accounts:dashboard")
    initial = {"role": "agent"} if request.GET.get("as") == "agent" else None
    form = SignupForm(request.POST or None, initial=initial)
    next_url = request.POST.get("next") or request.GET.get("next") or ""
    if next_url and not url_has_allowed_host_and_scheme(next_url, {request.get_host()}, request.is_secure()):
        next_url = ""
    ip = client_ip(request)
    if request.method == "POST":
        if form.data.get("website_url", "").strip():  # honeypot: look successful, save nothing
            record(f"signup-h:{ip}", 3600)
            return redirect("accounts:login")
        if form.is_valid():
            if over_limit(f"signup-h:{ip}", SIGNUP_HOURLY):
                response = render(request, "pages/rate_limited.html", status=429)
                response["Retry-After"] = "3600"
                return response
            data = form.cleaned_data
            is_agent = data["role"] == Profile.Role.AGENT
            with transaction.atomic():
                user = User.objects.create_user(username=data["email"], email=data["email"], password=data["password"], first_name=data["display_name"][:150])
                Profile.objects.create(
                    user=user,
                    role=data["role"],
                    display_name=data["display_name"],
                    phone=data["phone"],
                    agency_name=data.get("agency_name", "").strip() if is_agent else "",
                    agent_status=Profile.AgentStatus.PENDING if is_agent else Profile.AgentStatus.NONE,
                )
                AuditLog.record("account", user.pk, "signup", actor_label="visitor", to_value=data["role"])
            record(f"signup-h:{ip}", 3600)
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            messages.success(request, "Your account is ready." + (" Our team will approve your agent account before your listings go live." if is_agent else ""))
            return redirect(next_url or "accounts:dashboard")
    form.decorate()
    error_items = [(f"id_{n}", form.fields[n].label, e[0]) for n, e in form.errors.items() if n in form.fields]
    email_taken = any(e.code == "email_taken" for e in form.errors.as_data().get("email", []))
    return render(
        request,
        "accounts/signup.html",
        {"form": form, "error_items": error_items, "email_taken": email_taken, "next": next_url, "page_title": "Create an account"},
    )


class AccountLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = AccountLoginForm
    redirect_authenticated_user = False
    extra_context = {"page_title": "Sign in"}

    def post(self, request, *args, **kwargs):
        username = request.POST.get("username", "")[:150]
        if over_limit(f"login-ip:{client_ip(request)}", LOGIN_FAILS) or (username and over_limit(_user_key(username), LOGIN_FAILS)):
            response = render(request, "pages/rate_limited.html", status=429)
            response["Retry-After"] = str(LOGIN_WINDOW)
            return response
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        record(f"login-ip:{client_ip(self.request)}", LOGIN_WINDOW)
        username = self.request.POST.get("username", "")[:150]
        if username:
            record(_user_key(username), LOGIN_WINDOW)
        return super().form_invalid(form)

    def form_valid(self, form):
        cache.delete(f"rl:login-ip:{client_ip(self.request)}")
        cache.delete("rl:" + _user_key(form.get_user().get_username()))
        return super().form_valid(form)

    def get_success_url(self):
        target = self.get_redirect_url()
        if target and url_has_allowed_host_and_scheme(target, {self.request.get_host()}, self.request.is_secure()):
            return target
        return "/account/"


class AccountPasswordResetView(PasswordResetView):
    template_name = "accounts/password_reset.html"
    email_template_name = "emails/password_reset.txt"
    subject_template_name = "emails/password_reset_subject.txt"
    form_class = AccountPasswordResetForm
    success_url = reverse_lazy("accounts:password_reset_done")
    extra_context = {"page_title": "Reset your password"}

    @method_decorator(rate_limit("pw-reset", 10, 3600))
    def dispatch(self, *args, **kwargs):
        return super().dispatch(*args, **kwargs)


class AccountPasswordResetConfirmView(PasswordResetConfirmView):
    form_class = SingleFieldSetPasswordForm
    template_name = "accounts/password_reset_confirm.html"
    success_url = reverse_lazy("accounts:password_reset_complete")
    extra_context = {"page_title": "Choose a new password"}


@require_POST
def sign_out(request):
    logout(request)
    return redirect("listings:home")


@account_required
def dashboard(request):
    profile = request.user.profile
    listings = list(
        Listing.objects.filter(owner=request.user).select_related("suburb", "city").prefetch_related("images").order_by("-created_at")
    )
    waiting = ContactRequest.objects.filter(listing__owner=request.user, status=ContactRequest.Status.PENDING).count()
    return render(
        request,
        "accounts/dashboard.html",
        {"profile": profile, "listings": listings, "waiting": waiting, "page_title": "My account", "active": "listings"},
    )


@account_required
@require_POST
def listing_action(request, pk):
    """The owner or agent keeps their own listing honest: reconfirm, mark unavailable, or put it back."""
    listing = get_object_or_404(Listing, pk=pk, owner=request.user)  # someone else's listing is a 404, not a hint
    action = request.POST.get("action", "")
    label = f"owner: {request.user.profile.display_name}"[:60]
    try:
        if action == "reconfirm":
            listing.reconfirm(actor_label=label)
            messages.success(request, "Thanks. We have recorded today as the day you confirmed it is still available.")
        elif action == "unavailable":
            if listing.status == Listing.Status.PUBLISHED:
                listing.transition("rented", actor_label=label, note="Marked unavailable by the owner")
            messages.success(request, "Marked unavailable. It is hidden from the site now.")
        elif action == "available":
            if listing.status == Listing.Status.RENTED:
                listing.transition("published", actor_label=label, note="Marked available again by the owner")
            else:
                listing.reconfirm(actor_label=label)
            messages.success(request, "It is live again.")
        else:
            messages.error(request, "That action is not available.")
    except InvalidTransition as exc:
        messages.error(request, str(exc))
    return redirect("accounts:dashboard")
