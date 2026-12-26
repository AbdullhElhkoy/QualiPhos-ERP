"""choices: moved verbatim out of dcp/models.py."""

from django.utils.translation import gettext_lazy as _


PROPERTIES = [
    ("MC", "M.C", "%"),
    ("P2O5", "P2O5", "%"),
    ("F", "F", "ppm"),
    ("CL", "Cl", "%"),
    ("BD", "B.D", ""),
    ("CA", "Ca", "%"),
]



PROPERTY_CODES = [code for code, _label, _unit in PROPERTIES]



PROPERTY_LABELS = {code: label for code, label, _unit in PROPERTIES}



PROPERTY_UNITS = {code: unit for code, _label, unit in PROPERTIES}



CLASS_CHOICES = [
    ("G", "G"),
    ("Y", "Y"),
    ("GY", "G+Y"),
    ("B", "B"),
    ("W", "W"),
    ("R", "R"),
]



CLASS_LABELS = dict(CLASS_CHOICES)



DISPOSITION = {
    "G": "EXP",
    "Y": "EXP",
    "GY": "EXP",
    "B": "EXP",
    "W": "DOM",
    "R": "NC",
}



DISPOSITION_LABELS = {
    "EXP": _("مطابق — تصدير"),
    "DOM": _("محلي"),
    "NC": _("غير مطابق"),
}



SILO_CHOICES = [
    ("A", "A"),
    ("B", "B"),
    ("C", "C"),
    ("S", "S"),
]



SHIFT_CHOICES = [
    (1, _("أولى")),
    (2, _("ثانية")),
    (3, _("ثالثة")),
]



SHIFT_GROUP_CHOICES = [
    ("A", "A"),
    ("B", "B"),
    ("C", "C"),
    ("D", "D"),
]



PHYSICAL_CAUSE_KINDS = ("PHYS",)



LOADING_TYPES = [
    ("EXPORT", _("تصدير")),
    ("DOMESTIC", _("محلي")),
]



DELIVERY_DESTINATIONS = [
    ("STORE", _("المخزن")),
]



CUSTOMER_RETURN_DISPOSALS = [
    ("dispose", _("تصرف")),
    ("sale", _("بيع")),
    ("load", _("تحميل")),
]



SALES_KINDS = [
    ("export", "اخطار تصدير"),
    ("local", "عميل محلى"),
]



SALES_ITEM_CODE = "400001076"



SALES_ITEM_NAME = "ثنائي فوسفات الكالسيوم"



SALES_SECTOR = "DCP"



SALES_UNITS = [
    ("TO", "طن"),
    ("KG", "كجم"),
    ("BAG", "شيكارة"),
]



SALES_PALLETS = [
    ("pallets", _("رص على بالات")),
    ("sacks", _("رص على شكاير")),
]



SALES_PALLET_LABELS = dict(SALES_PALLETS)



SALES_UNIT_LABELS = dict(SALES_UNITS)



SALES_KIND_LABELS = dict(SALES_KINDS)

