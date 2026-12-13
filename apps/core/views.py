from django.http import HttpResponse
from django.views.decorators.http import require_GET
from django.views.generic import TemplateView


class StaticPage(TemplateView):
    title = ""
    description = ""

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["page_title"] = self.title
        if self.description:
            ctx["meta_description"] = self.description
        return ctx


@require_GET
def robots_txt(request):
    from django.conf import settings

    lines = [
        "User-agent: *",
        "Disallow: /manage-listing/",
        "Disallow: /django-admin/",
        "Disallow: /account/",
        "Disallow: /request/",
        "Disallow: /introductions/",
        "Disallow: /reports/",
        "Disallow: /favourites/",
        "Disallow: /search/count/",
        "Disallow: /locations/",
        "Disallow: /listings/*/enquire/",
        "Disallow: /listings/*/request/",
        "Disallow: /listings/*/report/",
        "",
    ]
    if settings.MANAGE_PREFIX == "manage/":
        lines.insert(1, "Disallow: /manage/")  # a private console address is never written here
    base = settings.SITE_URL or request.build_absolute_uri("/").rstrip("/")
    lines.append(f"Sitemap: {base}/sitemap.xml")
    return HttpResponse("\n".join(lines) + "\n", content_type="text/plain")

