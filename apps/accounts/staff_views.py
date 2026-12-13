from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.core.models import AuditLog
from apps.moderation.decorators import staff_required

from .models import Profile


@staff_required
def agents(request):
    base = Profile.objects.filter(role=Profile.Role.AGENT).select_related("user")
    return render(
        request,
        "manage/agents.html",
        {
            "pending": base.filter(agent_status=Profile.AgentStatus.PENDING),
            "approved": base.filter(agent_status=Profile.AgentStatus.APPROVED),
            "suspended": base.filter(agent_status=Profile.AgentStatus.SUSPENDED),
            "page_title": "Agents",
            "active": "agents",
        },
    )


@staff_required
@require_POST
def agent_act(request, pk):
    profile = get_object_or_404(Profile, pk=pk, role=Profile.Role.AGENT)
    action = request.POST.get("action")
    moves = {"approve": Profile.AgentStatus.APPROVED, "suspend": Profile.AgentStatus.SUSPENDED}
    if action not in moves:
        messages.error(request, "That action is not available.")
        return redirect("manage:agents")
    before = profile.agent_status
    profile.agent_status = moves[action]
    profile.agent_note = request.POST.get("note", "").strip()[:300]
    profile.save(update_fields=["agent_status", "agent_note"])
    if action == "suspend":  # a suspended agent's live listings are hidden at once
        from apps.listings.models import Listing

        for listing in Listing.objects.filter(owner=profile.user, status=Listing.Status.PUBLISHED):
            listing.transition("paused", actor=request.user, note="Agent suspended", pause_reason="agent_suspended")
    AuditLog.record("account", profile.user_id, f"agent_{action}", actor=request.user, from_value=before, to_value=profile.agent_status, note=profile.agent_note)
    messages.success(request, f"{profile.display_name}: {profile.get_agent_status_display().lower()}.")
    return redirect("manage:agents")
