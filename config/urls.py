from django.urls import path
from django.views.generic import RedirectView

from ledger import views as v

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="today")),
    path("autentificare", v.signin, name="signin"),
    path("iesire", v.signout, name="signout"),
    path("azi", v.dashboard, name="today"),
    path("facturi", v.dashboard, {"all_invoices": True}, name="invoices"),
    path("facturi/<int:pk>", v.invoice, name="invoice"),
    path("clienti", v.clients, name="clients"),
    path("clienti/<int:pk>", v.customer, name="customer"),
    path("clienti/<int:pk>/mesaj", v.compose, name="compose"),
    path("clienti/<int:pk>/verifica", v.check_message, name="check_message"),
    path("estimare", v.forecast, name="forecast"),
    path("import", v.imports, name="imports"),
    path("export", v.export, name="export"),
    path("echipa", v.team, name="team"),
]
