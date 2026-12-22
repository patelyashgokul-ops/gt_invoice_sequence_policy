{
    "name": "Invoice Sequence Policy by Journal",
    "summary": "Validate journal numbering policies and preview draft invoice references",
    "author": "Golok Technology",
    "support": "patelyash.gokul@gmail.com",
    "category": "Accounting",
    "version": "20.0.1.0.0",
    "license": "OPL-1",
    "price": 19.0,
    "currency": "USD",
    "depends": ["account"],
    "data": [
        "security/ir.access.csv",
        "views/invoice_sequence_policy_views.xml",
        "views/account_journal_views.xml",
        "views/account_move_views.xml",
    ],
    "installable": True,
}
