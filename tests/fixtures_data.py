"""Deterministic fixture data for the refactor safety net.

One user per role, one user per shift group, and data for every section of the
app, built in a fixed order so primary keys (and therefore every URL that takes
a pk) are stable across runs.  Everything here goes through the ORM directly;
no view or form is used, so the dataset does not change when the views module
is split.
"""

from __future__ import annotations

import base64
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.utils import timezone

from accounts.models import User
from dcp.models import (
    Bag,
    Batch,
    ChatMessage,
    ChatRead,
    ChatRoom,
    ChurchAcidIssue,
    ChurchBagProduction,
    ChurchIndustrialConversion,
    ChurchIndustrialIssue,
    Country,
    CNumberSettings,
    Customer,
    CustomerReturn,
    CustomerReturnDisposal,
    Cycle,
    DcpReport,
    Delivery,
    DeliveryLine,
    ExportBagsContainer,
    ExportBagsLoading,
    Loading,
    LoadingLine,
    LoadingSlip,
    LoadingSlipLine,
    LocalLoading,
    LocalLoadingRow,
    NoteEdit,
    ChemistryEdit,
    PackingBatch,
    PackingBoxNumbers,
    PackingSpec,
    Preparation,
    Reason,
    SackGroup,
    SalesInstalment,
    SalesNotice,
    SalesNoticeSeen,
    SalesNotification,
    SalesNotificationItem,
    SampleGroup,
    SpecLimit,
    SpecSheet,
    WarehouseReturn,
)

# A 16x16 PNG, fixed bytes so the SpecSheet row is identical on every run.
SPEC_SHEET_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAAAJUlEQVR42u3NMQEAAAgDoJnc6BpjDyRg"
    "blXVJwABAgQIECBAgAABAgQIECDgYwGzAAHmAAAAAElFTkSuQmCC"
)

PASSWORDS = "Passw0rd!2026"


def _user(username, name, role, shift="", **extra):
    user = User.objects.create_user(
        username=username,
        password=PASSWORDS,
        first_name=name,
        role=role,
        shift_group=shift,
        **extra,
    )
    return user


def build_fixtures():
    """Create the whole dataset; returns a dict of the objects scenarios need."""
    from tests.support import reset_sequences

    reset_sequences()
    today = date(2026, 12, 25)

    # -- users ------------------------------------------------------------
    admin = _user("admin", "أدمن النظام", User.ROLE_ADMIN, "A", is_superuser=True, is_staff=True)
    manager = _user("manager", "مدير المصنع", User.ROLE_MANAGER, "B")
    dept_head = _user("dept", "رئيس القسم", User.ROLE_DEPARTMENT_HEAD, "C")
    shift_head = _user("shift_a", "رئيس وردية أ", User.ROLE_SHIFT_HEAD, "A")
    chemist = _user("chem_a", "كميائي أ", User.ROLE_CHEMIST, "A")
    supervisor = _user("sup_a", "مشرف أ", User.ROLE_SUPERVISOR, "A")
    specialist = _user("spec_a", "أخصائي أ", User.ROLE_SPECIALIST, "A")
    specialist_b = _user("spec_b", "أخصائي ب", User.ROLE_SPECIALIST, "B")
    inactive = _user("gone", "حساب مقفول", User.ROLE_SPECIALIST, "A", is_active=False)
    notice_user = _user(
        "notices", "مشرف إخطارات", User.ROLE_SPECIALIST, "A", can_enter_notices=True
    )

    # -- reference data ---------------------------------------------------
    # Migrations already seed cycle 12 and one CNumberSettings row; reuse them.
    cycle1 = Cycle.objects.get(number=12)
    cycle1.started_at = timezone.now() - timedelta(days=6)
    cycle1.save(update_fields=["started_at"])
    cycle2 = Cycle.objects.create(number=11)
    cnumber = CNumberSettings.load()
    cnumber.start_number = 1
    cnumber.current_number = 12
    cnumber.tons_per_step = 10000
    cnumber.tons_counted = Decimal("250.50")
    cnumber.save()
    for code, low, high in (
        ("MC", "0", "3"), ("P2O5", "39", "41.5"), ("F", "0", "1600"),
        ("CL", "0", "1"), ("BD", "0", "1.1"), ("CA", "26", "27"),
    ):
        SpecLimit.objects.create(
            property=code, min_value=Decimal(low), max_value=Decimal(high),
            effective_from=date(2026, 1, 1), note="حدود التشغيل", created_by=dept_head,
        )
    SpecSheet.objects.create(image=SPEC_SHEET_PNG, content_type="image/png", uploaded_by=manager)

    reason_rc = Reason.objects.create(kind="R", code="M.C", label="رطوبة عالية")
    reason_rc2 = Reason.objects.create(kind="R", code="P2O5", label="فوسفور واطي")
    reason_wc = Reason.objects.create(kind="W", code="COLOR", label="لون")
    # PHYS reasons are seeded by migration dcp.0002; keep the seeded rows.
    reason_phys, _ = Reason.objects.get_or_create(
        kind="PHYS", code="IM", defaults={"label": "شوائب"}
    )
    Reason.objects.get_or_create(kind="PHYS", code="OVER", defaults={"label": "تحميل زايد"})
    Reason.objects.get_or_create(kind="PHYS", code="COLOR", defaults={"label": "لون فيزيائي"})

    # -- production reports and bags --------------------------------------
    report_now = DcpReport.objects.create(
        date=today, shift_no=1, shift_group="A", cycle_day=5, note="وردية الصبح", created_by=shift_head
    )
    report_b = DcpReport.objects.create(
        date=today, shift_no=2, shift_group="B", cycle_day=5, created_by=shift_head
    )
    report_prev = DcpReport.objects.create(
        date=today - timedelta(days=1), shift_no=1, shift_group="C", cycle_day=4, created_by=shift_head
    )
    report_old = DcpReport.objects.create(
        date=today - timedelta(days=2), shift_no=3, shift_group="D", cycle_day=3, created_by=manager
    )

    batch1 = Batch.objects.create(report=report_now, code="OV W 1126", batch_type="TYPE-A")

    group1 = SampleGroup.objects.create(
        report=report_now, cycle=cycle1, code="A-1-10", default_silo="A",
        mc=Decimal("2.1000"), p2o5=Decimal("40.2000"), f_ppm=Decimal("1500.0000"),
        cl=Decimal("0.4000"), bd=Decimal("1.0000"), ca=Decimal("26.5000"),
        classification="G", rc_codes="", wc_codes="", note="عينة الصبح",
        open_note="ملاحظة مفتوحة للعينة", created_by=chemist,
    )
    group2 = SampleGroup.objects.create(
        report=report_now, cycle=cycle1, code="A-1-11", default_silo="B",
        mc=Decimal("2.4000"), p2o5=Decimal("40.8000"), f_ppm=Decimal("1700.0000"),
        cl=Decimal("0.6000"), bd=Decimal("1.0500"), ca=Decimal("26.2000"),
        classification="Y", rc_codes="M.C", wc_codes="", rc_reason=reason_rc,
        created_by=chemist,
    )
    group3 = SampleGroup.objects.create(
        report=report_prev, cycle=cycle1, code="C-1-10", default_silo="C",
        mc=Decimal("3.2000"), p2o5=Decimal("38.5000"), f_ppm=Decimal("1800.0000"),
        cl=Decimal("1.2000"), bd=Decimal("1.1500"), ca=Decimal("26.0000"),
        classification="R", rc_codes="M.C+P2O5", rc_reason=reason_rc2,
        created_by=chemist,
    )

    bags = []
    for number in range(1, 7):
        bags.append(Bag.objects.create(
            report=report_now, group=group1 if number <= 4 else group2, cycle=cycle1,
            number=number, c_number=12, silo="A", weight_kg=Decimal("1000.00"),
            batch=batch1, height_cm=Decimal("95.0"), height_pick="G",
            classification="G" if number <= 4 else "Y", is_test=(number == 6),
        ))
    bags.append(Bag.objects.create(
        report=report_b, group=group2, cycle=cycle1, number=7, c_number=12, silo="B",
        weight_kg=Decimal("1000.00"), classification="Y",
    ))
    bags.append(Bag.objects.create(
        report=report_b, group=group2, cycle=cycle1, number=8, c_number=12, silo="B",
        weight_kg=Decimal("1000.00"), classification="G",
    ))
    bags.append(Bag.objects.create(
        report=report_prev, group=group3, cycle=cycle1, number=9, c_number=11, silo="C",
        weight_kg=Decimal("1000.00"), classification="R", rc_reason=reason_rc2,
        physical_cause=reason_phys, classification_override="R",
    ))
    bags.append(Bag.objects.create(
        report=report_old, group=None, cycle=cycle2, number=10, c_number=10, silo="D",
        weight_kg=Decimal("1000.00"), classification="W",
    ))

    NoteEdit.objects.create(
        group=group1, edited_by=dept_head, old_value="عينة قديمة", new_value="عينة الصبح"
    )
    ChemistryEdit.objects.create(
        group=group1, edited_by=dept_head, bag=bags[0], param="MC",
        old_value="2.3000", new_value="2.1000",
    )

    # -- packing ----------------------------------------------------------
    packing_export = PackingBatch.objects.create(
        name="OV W", number="1126", kind="export", created_by=dept_head
    )
    packing_local = PackingBatch.objects.create(
        name="OV W", number="0127", kind="local", created_by=dept_head
    )
    PackingBoxNumbers.objects.create(kind="export", number_1="1126", number_2="0127")
    PackingBoxNumbers.objects.create(kind="local", number_1="0127", number_2="1128")
    packing_spec = PackingSpec.current()
    packing_spec.batch_rule = "OV W + رقم الخانة"
    packing_spec.extra_rules = "الشكارة 25 كجم"
    packing_spec.updated_by = manager
    packing_spec.save()

    sack_group = SackGroup.objects.create(
        source_bag=bags[2], sacks_count=40, weight_per_sack_kg=Decimal("25.00"),
        packing_batch="OV W 1126", pallet_no=1, classification="G", report=report_now,
        note="شكاير الصبح", created_by=shift_head,
    )
    SackGroup.objects.create(
        source_bag=bags[7], sacks_count=20, weight_per_sack_kg=Decimal("25.00"),
        packing_batch="OV W 0127", pallet_no=1, classification="Y", report=report_b,
        created_by=shift_head,
    )

    # -- sales notifications ---------------------------------------------
    country = Country.objects.create(name="مصر")
    Country.objects.create(name="السعودية")
    customer = Customer.objects.create(name="شركة أكمي", code="C-01", country=country)
    customer_local = Customer.objects.create(name="عميل محلي", code="C-02", country=country)

    notice_export = SalesNotification.objects.create(
        kind="export", number=1, date=today, country="السعودية", pi="G115",
        customer_name="شركة أكمي", customer_code="C-01", pallets="pallets",
        container_cap="20", bags="40", sacks="1000", notes="شحنة أولى",
        batch_no="OV W 1126", created_by=notice_user,
    )
    SalesNotificationItem.objects.create(
        notification=notice_export, code="400001076", quantity=Decimal("80.00"), unit="TO",
        position=0,
    )
    instalment_export = SalesInstalment.objects.create(
        notification=notice_export, pi="G115", batch_no="OV W 1126",
        quantity=Decimal("40.00"), bags="20", sacks="500", pallets="pallets",
        container_cap="20", position=0,
    )
    SalesInstalment.objects.create(
        notification=notice_export, pi="G116", batch_no="OV W 1126",
        quantity=Decimal("40.00"), bags="20", sacks="500", pallets="pallets",
        container_cap="20", position=1,
    )
    notice_local = SalesNotification.objects.create(
        kind="local", number=1, date=today, customer_name="عميل محلي",
        customer_code="C-02", sacks="200", created_by=notice_user,
    )
    SalesNotificationItem.objects.create(
        notification=notice_local, quantity=Decimal("20.00"), unit="TO", position=0,
    )
    sales_notice = SalesNotice.objects.create(
        kind="add", title="إخطار تصدير 1", customer="شركة أكمي",
        item_summary="80 طن", change_summary="إضافة إخطار", actor=notice_user,
    )
    SalesNoticeSeen.objects.create(notice=sales_notice, user=admin)

    # -- preparation, loading, delivery ----------------------------------
    Preparation.objects.create(
        bag=bags[0], section="bags_export", notification=notice_export,
        instalment=instalment_export, packing_batch="OV W 1126", sacks_count=40,
        report=report_now, note="تجهيز أول", created_by=shift_head,
    )
    Preparation.objects.create(
        bag=bags[2], section="sacks_export", notification=notice_export,
        instalment=instalment_export, packing_batch="OV W 1126", sacks_count=40,
        report=report_now, created_by=shift_head,
    )
    Preparation.objects.create(
        bag=bags[7], section="sacks_local", packing_batch="OV W 0127",
        sacks_count=20, report=report_b, created_by=shift_head,
    )

    slip = LoadingSlip.objects.create(
        section="bags_export", report=report_now, date=today, notification=notice_export,
        instalment=instalment_export, product="DCP", country="السعودية",
        customer_name="شركة أكمي", dom_exp="EXP", packing="بالتات", bn="OV W 1126",
        net_wt=Decimal("40000.00"), gross_wt=Decimal("42000.00"), premission_no="PR-1",
        batch_no="OV W 1126", note="قائمة أولى", created_by=shift_head,
    )
    LoadingSlipLine.objects.create(slip=slip, container_no="CONT-1", bags_numbers="1 2", position=0)
    LoadingSlipLine.objects.create(slip=slip, container_no="CONT-2", bags_numbers="3 4", position=1)
    LoadingSlip.objects.create(
        section="sacks_local", report=report_now, date=today, customer_name="عميل محلي",
        dom_exp="DOM", packing="شكاير", net_wt=Decimal("20000.00"),
        gross_wt=Decimal("21000.00"), batch_no="OV W 0127", created_by=shift_head,
    )

    loading = Loading.objects.create(
        report=report_now, customer=customer, country=country, loading_type="EXPORT",
        container_no="CONT-1", classification="G", note="تحميل أول", created_by=shift_head,
    )
    LoadingLine.objects.create(loading=loading, bag=bags[3])
    LoadingLine.objects.create(loading=loading, bag=bags[4])

    delivery = Delivery.objects.create(
        report=report_now, destination="STORE", customer=customer,
        broom_kg=Decimal("120.00"), note="تسليم أول", created_by=shift_head,
    )
    DeliveryLine.objects.create(delivery=delivery, bag=bags[1])
    delivery2 = Delivery.objects.create(
        report=report_now, destination="STORE", broom_kg=Decimal("60.00"), created_by=shift_head,
    )
    DeliveryLine.objects.create(delivery=delivery2, sack_group=sack_group)

    WarehouseReturn.objects.create(
        kind="bag", report=report_now, delivery_at=timezone.now() - timedelta(hours=3),
        ton_number=2, c_number="12", batch="OV W 1126", sacks_count=0,
        bag=bags[1], note="مرتجع أول", created_by=shift_head,
    )

    customer_return = CustomerReturn.objects.create(
        customer=customer, customer_name="شركة أكمي", returned_on=today,
        tons=Decimal("12.50"), note="مرتجع عميل", report=report_now, created_by=shift_head,
    )
    CustomerReturnDisposal.objects.create(
        customer_return=customer_return, kind="dispose", tons=Decimal("2.50"),
        disposed_on=today, note="تصرف", created_by=shift_head,
    )

    # -- export bags loading ---------------------------------------------
    export_loading = ExportBagsLoading.objects.create(
        section="bags_export", notification=notice_export, instalment=instalment_export,
        date=today, report=report_now, qc_specialist=specialist,
        qc_specialist_name="أخصائي أ", qc_chemist=chemist, qc_chemist_name="كميائي أ",
        qc_chemist_role="chemist",
    )
    ExportBagsContainer.objects.create(
        loading=export_loading, container_no="CONT-1", gross_wt=Decimal("21000.00"),
        net_wt=Decimal("20000.00"), position=0,
    )
    ExportBagsContainer.objects.create(
        loading=export_loading, container_no="CONT-2", container_no_2="CONT-3",
        gross_wt=Decimal("21000.00"), net_wt=Decimal("20000.00"), position=1,
    )
    ExportBagsLoading.objects.create(
        section="sacks_export", notification=notice_export, instalment=instalment_export,
        date=today, report=report_now, qc_specialist_name="أخصائي أ",
        qc_chemist=chemist, qc_chemist_name="كميائي أ", qc_chemist_role="chemist",
    )

    # -- local loading ----------------------------------------------------
    local_loading = LocalLoading.objects.create(
        section="sacks_local", date=today, report=report_now, customer=customer_local,
        customer_name="عميل محلي", car_number="ABC-123", note="تحميل محلي",
        qc_specialist_name="أخصائي أ", qc_chemist=chemist, qc_chemist_name="كميائي أ",
        qc_chemist_role="chemist", created_by=shift_head,
    )
    LocalLoadingRow.objects.create(
        loading=local_loading, loading_type="فرش", gross_wt=Decimal("21000.00"),
        net_wt=Decimal("20000.00"), position=0,
    )
    LocalLoadingRow.objects.create(
        loading=local_loading, loading_type="بالتات", gross_wt=Decimal("10500.00"),
        net_wt=Decimal("10000.00"), position=1,
    )

    # -- church (broom / industrial) -------------------------------------
    ChurchBagProduction.objects.create(
        date=today, report=report_now, shift_no=1, shift_group="A", quantity=120,
        note="إنتاج الكنسة", created_by=shift_head,
    )
    ChurchIndustrialConversion.objects.create(
        date=today, report=report_now, shift_no=1, shift_group="A",
        broom_quantity=100, industrial_quantity=95, note="تدوير", created_by=shift_head,
    )
    ChurchIndustrialIssue.objects.create(
        date=today, report=report_now, shift_no=1, shift_group="A", quantity=80,
        note="تسليم صناعى", created_by=shift_head,
    )
    ChurchAcidIssue.objects.create(
        date=today, report=report_now, shift_no=1, shift_group="A", source="broom",
        quantity=30, note="صرف حمض", created_by=shift_head,
    )
    ChurchAcidIssue.objects.create(
        date=today - timedelta(days=1), report=report_prev, shift_no=1, shift_group="C",
        source="floor", quantity=10, note="صف قديم", created_by=manager,
    )

    # -- chat -------------------------------------------------------------
    general = ChatRoom.general()
    shift_room = ChatRoom.shift("A")
    dm = ChatRoom.dm(admin, specialist)
    ChatMessage.objects.create(room=general, author=admin, text="صباح الخير", created_at=timezone.now() - timedelta(hours=2))
    ChatMessage.objects.create(room=general, author=specialist, text="صباح النور", created_at=timezone.now() - timedelta(hours=1))
    ChatMessage.objects.create(room=shift_room, author=shift_head, text="وردية أ جاهزة", created_at=timezone.now() - timedelta(minutes=50))
    ChatMessage.objects.create(room=dm, author=admin, text="كلمني", created_at=timezone.now() - timedelta(minutes=20))
    ChatRead.objects.create(room=general, user=admin, last_read_at=timezone.now() - timedelta(hours=3))

    # كل حساب بياخد صلاحياته من دوره ومصانعه، زي ما كان بيدخل النهاردة.
    from accounts.permissions import grant_defaults

    for user in User.objects.all():
        grant_defaults(user)

    return {
        "users": {
            "admin": admin, "manager": manager, "dept_head": dept_head,
            "shift_head": shift_head, "chemist": chemist, "supervisor": supervisor,
            "specialist": specialist, "specialist_b": specialist_b,
            "inactive": inactive, "notice_user": notice_user,
        },
        "reports": {
            "now": report_now, "b": report_b, "prev": report_prev, "old": report_old,
        },
        "bags": bags,
        "groups": {"g1": group1, "g2": group2, "g3": group3},
        "customer": customer,
        "customer_return": customer_return,
        "notification": notice_export,
        "instalment": instalment_export,
        "rooms": {"general": general, "shift": shift_room, "dm": dm},
        "sales_notice": sales_notice,
        "sack_group": sack_group,
        "delivery": delivery,
        "packing_export": packing_export,
    }
