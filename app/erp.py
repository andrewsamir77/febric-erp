"""شيم توافق: منطق الحركة بقى في app/services، والواجهة لسه بتنادي من هنا.

الطبقات: ui ← services ← repositories/db. الملف ده مجرد إعادة تصدير.
"""

from app.errors import BusinessError
from app.money import D, money, qty
from app.repos.docs import next_sys_no as _next_sys_no
from app.services.dye import (create_dye_receipt, dye_docs, dye_lines,
                              raw_lots_for_dyehouse)
from app.services.purchases import (CASH, CREDIT, OVERSELL_KG, create_purchase,
                                    lots_of_doc,
                                    lines_with_ids as purchase_lines_with_ids,
                                    purchase_docs, purchase_lines,
                                    set_prices as set_purchase_prices,
                                    unpriced_docs)
from app.services.reports import (colors_list, customer_statement, customers_list,
                                  products_list,
                                  dyehouse_account, dyehouse_statement,
                                  dyehouses_list, rep_statement, treasuries_list,
                                  reps_list, supplier_statement, suppliers_list,
                                  warehouse_movements, warehouse_stock,
                                  warehouses_list)
from app.services.sales import (create_sale, doc_header as sale_doc_header,
                                lots_for_sale, resolve_customer, sale_docs,
                                sale_lines)

__all__ = [
    "BusinessError", "D", "money", "qty", "CASH", "CREDIT", "OVERSELL_KG",
    "create_purchase", "purchase_docs", "purchase_lines", "unpriced_docs",
    "purchase_lines_with_ids", "set_purchase_prices",
    "create_dye_receipt", "dye_docs", "dye_lines", "raw_lots_for_dyehouse",
    "sale_doc_header",
    "create_sale", "lots_for_sale", "sale_docs", "sale_lines",
    "resolve_sale_customer",
    "suppliers_list", "dyehouses_list", "customers_list", "reps_list",
    "warehouses_list", "supplier_statement", "dyehouse_statement",
    "dyehouse_account", "treasuries_list",
    "customer_statement", "rep_statement", "warehouse_movements",
    "warehouse_stock", "_next_sys_no",
]


def resolve_sale_customer(customer_id, typed_name="", typed_code=None):
    """عميل الفاتورة: مختار من القايمة أو اسم جديد بيتسجل وقت الحفظ."""
    return resolve_customer(customer_id, typed_name, typed_code)

