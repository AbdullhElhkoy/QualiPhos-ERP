"""شاشات QualiPhos ERP."""

import json
import os
import random
import re
from uuid import uuid4
from collections import OrderedDict, defaultdict
from datetime import date, timedelta
from urllib.parse import urlencode
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from accounts.models import User
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.core.paginator import Paginator
from django.db.models import Count, Max, Q, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _t

from dcp import charts, listing, pdf, production, rotation, stats, testdata
from dcp.classification import (
    classify_bag, compose_codes, evaluate, final_classification, height_for_pick,
    missing_reasons, white_locked,
)
from dcp.exports import (
    all_bags_workbook, analysis_workbook, classify_workbook, listing_workbook,
)
from dcp import exports
from dcp.templatetags.dcp_numbers import trimnum
from dcp.models import (
    CNumberSettings,
    ChurchBagProduction,
    ChurchAcidIssue,
    CHURCH_ACID_SOURCES,
    ChurchIndustrialConversion,
    ChurchIndustrialIssue,
    LocalLoading,
    LocalLoadingRow,
    LOCAL_LOADING_KINDS,
    ChatMessage,
    ChatRead,
    ChatRoom,
    CLASS_CHOICES,
    DELIVERY_DESTINATIONS,
    LOADING_TYPES,
    Country,
    Customer,
    CustomerReturn,
    CustomerReturnDisposal,
    CUSTOMER_RETURN_DISPOSALS,
    Delivery,
    DeliveryLine,
    ExportBagsContainer,
    ExportBagsLoading,
    PackingBatch,
    PackingBoxNumbers,
    Loading,
    LoadingLine,
    LOADING_SECTIONS,
    PackingSpec,
    Preparation,
    SackGroup,
    WarehouseReturn,
    CLASS_LABELS,
    DISPOSITION,
    DISPOSITION_LABELS,
    PROPERTIES,
    PROPERTY_CODES,
    PROPERTY_LABELS,
    PREPARATION_SECTIONS,
    PROPERTY_UNITS,
    SILO_CHOICES,
    SHIFT_CHOICES,
    SHIFT_GROUP_CHOICES,
    Bag,
    Batch,
    Cycle,
    DcpReport,
    Reason,
    SampleGroup,
    SpecLimit,
    SpecSheet,
    SALES_KINDS,
    SALES_ITEM_CODE,
    SALES_ITEM_NAME,
    SALES_KIND_LABELS,
    SALES_PALLETS,
    SALES_SECTOR,
    SALES_UNIT_LABELS,
    SALES_UNITS,
    SalesNotice,
    SalesNoticeSeen,
    SalesInstalment,
    SalesNotification,
    SalesNotificationItem,
    trim_decimal,
)

from .common_views import can_manage, _shift_guard, _shift_report, _day_shift, _report_or_current, _dec, _as_date, _shift_people, _person_name, SACK_KG, sacks_per_bag, sacks_tons_value, sacks_tons, _ton_rows, _colour_reason, _delivery_when

from .production_views import ALL_BAGS_PER_PAGE, _classify_rows

from .loading_views import LOADING_SECTION_LIST

from .spec_views import spec

from .delivery_views import _bag_for_edit, _bag_from_ton, _delivery_report, _delivery_time, _delivery_window_note, _lock_delivery_tons, _report_from_query

from .preparation_views import _prep_where

from .returns_views import CUSTOMER_RETURN_EDIT_ROLES, _return_tons, _tons_text, return_what

from .packing_views import BATCH_EXPORT_BOX



# ---------------------------------------------------------------------------
# الدخول
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# الرئيسية
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# إنتاج البجزات — شبكة زي الإكسل
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# تقرير مصنع DCP
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# حدود المواصفة
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# أسباب R-C و W-C
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# التحليل
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# التحميل والتجهيز والتسليم والشكاير
# ---------------------------------------------------------------------------



# أقسام قائمة التحميل: ستة أقسام بالترتيب اللي اتحدد، وكل قسم هيتحدد حقوله لوحده.


# تقارير المصنع: خمسة تقارير بالترتيب اللي اتحدد، وكل واحد هيتحدد حقوله لوحده.



# فلاتر البيانات المسجلة: مجموعة وردية (A/B/C/D) في يوم، أو الشيفت الحالي، أو اليوم كله،
# وزيادة عليهم مدى تاريخ اختياري (من/إلى) — لسه موجود لحد ما يتقرر فيه.



# البيانات المسجلة: نفس سبعة أقسام الإدخال بالترتيب والاسم، وكل قسم بيعرض اللي اتسجل فيه.



# كيميائي الوردية بيتختار من الأدوار دي، من ناس الوردية الحالية



# ---------------------------------------------------------------------------
# مرتجع من المخزن: بيلغي تسليم سطر اتسلّم ويرجّع الكمية مكانها
# ---------------------------------------------------------------------------



# ---------------------------------------------------------------------------
# مرتجع من العملاء: كمية بالطن من غير رقم طن ولا رقم C
# ---------------------------------------------------------------------------



# الأدوار اللي ليها تعديل ومسح مرتجع العملاء على طول.

# «أو خلال الوردية»: سؤال مفتوح معاه — أي حد شغّال الوردية، ولا الأدوار التلاتة بس؟
# True = أي حد ورديته مفتوحة للتعديل (السلوك الحالي)، False = الأدوار اللي فوق بس.
# التغيير سطر واحد هنا وخلاص.



# التسليم: المخزن واحد، ومفيش كنسة ولا ملاحظة ولا عميل على الشاشة.
# صفوف البداية في شيت التسليم — الشيت بيزيد لوحده مع كل طن بيتكتب.



# ---------------------------------------------------------------------------
# تعديل التسليم: تغيير رقم الطن ورقم الـ C لسطر اتسلّم، أو شيل السطر نفسه.
# نفس نافذة التعديل بتاعة الوردية — مفيش نافذة جديدة.
# ---------------------------------------------------------------------------



# صفوف البداية في شيت تعبئة الشكاير — الشيت بيزيد لوحده مع كل طن بيتكتب.



# حالة خانة التصدير في صفحة باتشات الشكائر. الشغل دلوقتي على المحلي بس،
# والتصدير لسه (كل مساره زي ما هو: الباتشات والأرقام بتتخزن وتتقرا عادي):
#   "hidden" = الخانة مش ظاهرة خالص، والصفحة بتبان خانة واحدة (محلي).
#   "soon"   = الخانة ظاهرة بس مقفولة، وعليها علامة «لسه».
#   "open"   = زي الأول، الخانتين شغالين.
# خانة التصدير مبقتش تتكتب: باتشاتها بتتقرا من الإخطارات. المتغير باقي للتوافق بس.
if BATCH_EXPORT_BOX not in ("hidden", "soon", "open"):
    BATCH_EXPORT_BOX = "open"



# ---------------------------------------------------------------------------
# إخطارات المبيعات
# ---------------------------------------------------------------------------



# تعديل الإخطار: نفس مجموعة الأدوار اللي بتعدّل وتمسح مرتجع العملاء.



