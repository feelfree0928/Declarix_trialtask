"""Authoritative code sets for the Row 5.1 reconciliation (brief sections 4.1 and 4.3)."""

# Row 5.1 SAF-T TaxCode set (complete / authoritative, brief 4.1).
# Aggregate Base and VAT over ALL of these codes from PurchaseInvoices.
ROW51_CODES = frozenset({
    "300201", "300202", "300203", "300204", "300205",
    "320201", "320202", "320203", "320204", "320205",
    "330201", "330202", "330203", "330204", "330205",
    "340301", "340302", "340303", "340304", "340305",
    "350201", "350202", "350203", "350204", "350205",
    "360201", "360202", "360203", "360204", "360205",
    "370201", "370202", "370203", "370204", "370205",
    "390301", "390302", "390303", "390304", "390305",
})

# Only TaxType 300 lines are VAT lines; 000 (TaxCode 000000) is excluded.
VAT_TAX_TYPE = "300"

# Credit Note InvoiceType codes (brief 4.3). A document is also a Credit Note if it
# carries a <CreditNote> element, regardless of InvoiceType.
CREDIT_NOTE_TYPES = frozenset({
    "81", "83", "261", "262", "296", "308", "381", "396", "420", "458", "532",
})
