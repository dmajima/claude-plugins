from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse

from .models import Invoice


@login_required
def invoice_detail(request, invoice_id):
    try:
        invoice = Invoice.objects.get(pk=invoice_id)
    except Invoice.DoesNotExist:
        raise Http404()
    return JsonResponse(
        {
            "id": invoice.pk,
            "number": invoice.number,
            "amount": str(invoice.amount),
            "issued_on": invoice.issued_on.isoformat(),
            "billing_note": invoice.billing_note,
        }
    )
