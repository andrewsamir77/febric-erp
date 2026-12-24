# -*- coding: utf-8 -*-
"""Builds the English review document (HTML -> PDF)."""
import pathlib

def ar(t):
    return f'<span class="ar" dir="rtl" lang="ar">{t}</span>'

CSS = """
@page { size: A4; margin: 18mm 16mm 18mm 16mm; }
body { font-family: 'DejaVu Sans', 'Noto Sans Arabic', sans-serif; font-size: 10pt;
       line-height: 1.45; color: #1c2b33; }
h1 { font-size: 22pt; color: #143b49; margin: 0 0 4mm 0; }
h2 { font-size: 14pt; color: #143b49; margin: 8mm 0 2mm 0;
     border-bottom: 1.2pt solid #143b49; padding-bottom: 1mm; page-break-after: avoid; }
h3 { font-size: 11.5pt; color: #1f5b6e; margin: 5mm 0 1.5mm 0; page-break-after: avoid; }
p { margin: 0 0 2.2mm 0; text-align: justify; }
ul, ol { margin: 0 0 2.5mm 6mm; padding: 0; }
li { margin-bottom: 1.2mm; }
table { border-collapse: collapse; width: 100%; margin: 2mm 0 4mm 0; font-size: 9pt; }
th, td { border: 0.5pt solid #9fb3bd; padding: 1.3mm 2mm; vertical-align: top; text-align: left; }
th { background: #e8eff2; font-weight: bold; }
thead { display: table-header-group; }
tr { page-break-inside: avoid; }
tbody tr:first-child { page-break-before: avoid; }
.ar { font-family: 'Noto Naskh Arabic', 'Noto Sans Arabic', sans-serif; unicode-bidi: isolate; }
.cover { text-align: center; margin-top: 45mm; }
.cover .sub { font-size: 12pt; color: #4a6572; margin-top: 4mm; }
.cover .meta { margin-top: 30mm; font-size: 9.5pt; color: #4a6572; }
.note { background: #f4f8fa; border-left: 3pt solid #1f5b6e; padding: 2.5mm 3mm; margin: 3mm 0; }
.warn { background: #fdf3ec; border-left: 3pt solid #b5651d; padding: 2.5mm 3mm; margin: 3mm 0; }
.toc li { margin-bottom: 1mm; }
code { font-family: 'DejaVu Sans Mono', monospace; font-size: 8.5pt; background: #eef3f5;
       padding: 0 1mm; }
.newpage { page-break-before: always; }
"""

S = []

def h2(t): S.append(f"<h2>{t}</h2>")
def h3(t): S.append(f"<h3>{t}</h3>")
def p(t): S.append(f"<p>{t}</p>")
def note(t): S.append(f'<div class="note">{t}</div>')
def warn(t): S.append(f'<div class="warn">{t}</div>')
def ul(items): S.append("<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>")
def raw(t): S.append(t)

def table(headers, rows):
    out = ["<table>", "<thead><tr>" + "".join(f"<th>{h}</th>" for h in headers) + "</tr></thead><tbody>"]
    for r in rows:
        out.append("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>")
    out.append("</tbody></table>")
    S.append("\n".join(out))

# 1
h2("1. Purpose of this document")
p("This document describes the behaviour of the fabric wholesale system delivered to AlGehany Tex, screen by "
  "screen and rule by rule, so that an accountant or an operations reviewer can check the logic without reading "
  "the source code. It states what the program accepts, what it refuses, what each document does to stock, which "
  "accounting entry each document posts, how cost and selling price are produced, and which reports exist.")
p("Every screen name and field label is given in English with the Arabic label exactly as it appears in the "
  "program in brackets, for example: Customer " + ar("العميل") + ".")
note("<b>Build described.</b> Repository <code>febric-erp</code>, branch <code>main</code>, commit "
     "<code>385a100</code> (24 December 2026). Test suite at that commit: 39 suites, 1,145 assertions, 0 failures, "
     "run against PostgreSQL 16. The runnable Windows package was assembled from the same commit.")
warn("<b>What this document cannot claim.</b> The program has been executed and tested on Linux only. The Windows "
     "package has not been run on a Windows machine. Physical label printing and barcode scanning have not been "
     "tested with real hardware. Section 12 lists every open point and every untested area.")

# 2
h2("2. The business the system models")
p("The company is a fabric wholesale trader. It buys fabric and sells it in kilos and in pieces (a piece is "
  "called a " + ar("توب") + ", plural " + ar("أتواب") + "). There are exactly two supply flows:")
ul(["<b>Raw then dyed.</b> Raw fabric is bought from a supplier, sent to a dyehouse, dyed and packed, received "
    "back into a warehouse as finished fabric, and sold.",
    "<b>Bought finished.</b> Finished fabric is bought directly from a supplier and sold."])
p("There is no manufacturing, no yarn and no shaping. Colour is not a property of raw fabric: it is recorded "
  "when the lot comes back from the dyehouse. A raw lot has no colour anywhere in the program.")
h3("2.1 Vocabulary")
table(["Term", "Meaning in the system"], [
    ["Lot " + ar("لوط"), "The unit of stock. Every kilo and every piece belongs to a lot. A lot has a number, a "
     "product, a stage, a cost per kilo and a selling price per kilo."],
    ["Piece " + ar("توب") + " / " + ar("أتواب"), "The piece count of a lot, tracked beside the kilos."],
    ["Stage " + ar("المرحلة"), "Raw " + ar("خام") + " (at a dyehouse or in a raw warehouse), ready "
     + ar("جاهز") + ", or dyed " + ar("مصبوغ") + "."],
    ["Dyehouse " + ar("مصبغة") + " / " + ar("مصابغ"), "The third party that dyes and packs raw fabric."],
    ["Cost per kilo " + ar("تكلفة الكيلو"), "A computed number, never typed by the owner. Used by costing and profit."],
    ["Selling price " + ar("سعر البيع"), "A number the owner sets in ready pricing. Used by sales and customer returns."],
    ["Pricing " + ar("تسعير"), "Attaching money to an already saved document. One employee records facts; finance "
     "prices afterwards, possibly from another machine."],
])

# 3
h2("3. Users, roles, permissions and price visibility")
p("Every user belongs to a role. A role decides, for each screen, whether the screen is visible at all, and "
  "carries four separate rights on it: inquire " + ar("يستعلم") + ", add " + ar("يضيف") + ", edit "
  + ar("يعدّل") + " and cancel " + ar("يلغي") + ". A user without the right to see the screen does not find it in "
  "the navigation tree at all; a user who can see it but cannot add can open the screen and read, but save, "
  "add-line and delete are disabled.")
p("Two role-level flags exist beyond the per-screen rights:")
ul(["<b>Administrator</b> " + ar("مدير") + ": sees every screen and every price.",
    "<b>Sees prices</b> " + ar("يشوف الأسعار") + ": without it, prices are removed from grids, statements and "
    "totals while quantities stay visible. The removal happens in the data layer, so a price cannot leak through "
    "a total."])
p("Pricing screens require both the add right on the pricing screen and the sees-prices flag; a storekeeper cannot "
  "open " + ar("تسعير الخام") + " or " + ar("تسعير الجاهز") + " even if he can open the purchase screen.")
note("Two people can work at the same time on two machines against the same database: the person who records "
     "documents does not need to see prices, and the person who prices does not need to record documents.")

# 4
h2("4. Document numbering, saving and the period lock")
ul(["<b>Automatic number</b> " + ar("الرقم الآلي") + ": allocated from a database sequence per document type at "
    "saving time, so two users saving at the same instant cannot receive the same number.",
    "<b>External number</b> " + ar("رقم الإذن") + " / " + ar("رقم المستند") + ": free text for the supplier's or "
    "dyehouse's own reference. Not unique, not used for sequencing.",
    "<b>Posting</b>: saving a priced document posts its stock movement and its accounting entry inside one "
    "transaction. If any part fails, nothing is written. A document saved without prices posts neither stock nor "
    "entry until it is priced (section 7.1).",
    "<b>Editing and cancelling</b>: an existing document is reversed and re-posted; the original entry is never "
    "overwritten. Every posting writes a version snapshot and an audit record (user, time, document, action).",
    "<b>Period lock</b> " + ar("تاريخ القفل") + ": a date in settings. Any document dated on or before it is "
    "refused with a clear message. It is the only mechanism against back-dated postings; there is no month-end "
    "close beyond it."])

# 5
h2("5. Chart of accounts and posting rules")
p("The program posts double-entry journals automatically. Each entry is balanced by construction: if the two sides "
  "disagree the whole document rolls back. Party accounts are detail accounts under a parent, one per supplier, "
  "customer and dyehouse; the sum of the detail accounts must equal the parent.")
table(["Code", "Account", "Used by"], [
    ["1100", "Treasury " + ar("الخزينة"), "Cash receipts, cash sales, expenses, partner withdrawals"],
    ["1110", "Bank " + ar("البنك"), "Cheque collection into bank (outside the current flow)"],
    ["1120", "Cheques under collection " + ar("شيكات تحت التحصيل"), "Cheque screens only"],
    ["1200", "Customers " + ar("العملاء"), "Credit sales, customer returns, collections"],
    ["1300", "Finished inventory " + ar("مخزون جاهز"), "Ready purchases, dye receipts, cost of sales, returns, "
     "adjustments, revaluation"],
    ["1310", "Raw at dyehouses " + ar("خام عند المصابغ"), "Raw purchases, dye receipts, raw supplier returns"],
    ["2100", "Suppliers " + ar("الموردون"), "Purchases, supplier returns, supplier payments"],
    ["2200", "Dyehouses " + ar("المصابغ"), "Dye receipt fees, dyehouse payments"],
    ["3100", "Capital " + ar("رأس المال"), "Opening balances"],
    ["3300", "Partners " + ar("الشركاء"), "Partner capital and withdrawals"],
    ["4100", "Sales revenue " + ar("إيرادات البيع"), "Sales invoices"],
    ["4200", "Sales returns " + ar("مردودات مبيعات"), "Customer returns"],
    ["4300", "Discount allowed " + ar("خصم مسموح به"), "Reserved"],
    ["4400", "Discount earned " + ar("خصم مكتسب"), "Supplier discount payments"],
    ["5100", "Cost of goods sold " + ar("تكلفة المبيعات"), "Sales, customer returns"],
    ["5150", "Stock adjustments " + ar("تسويات مخزون"), "Stock adjustment documents"],
    ["5160", "Inventory revaluation " + ar("فروق إعادة التقييم"), "Revaluation documents"],
    ["5200", "Cost difference " + ar("فروق التكلفة"), "Reserved"],
    ["5300", "Samples " + ar("العينات"), "Sample issues"],
    ["5400", "Expenses " + ar("المصروفات"), "Expense documents, one account per expense type"],
])
h3("5.1 Entry per document")
table(["Document", "Debit", "Credit", "Notes"], [
    ["Raw purchase " + ar("أمر شراء خام"), "1310 — total", "2100 supplier — total",
     "Posted when priced, not when saved. An unpriced purchase posts nothing at all."],
    ["Ready purchase " + ar("أمر شراء منتج جاهز"), "1300 — total", "2100 supplier — total",
     "Stock enters the warehouse at pricing time."],
    ["Dye receipt " + ar("استلام من المصبغة"), "1300 — full lot cost",
     "1310 — raw cost consumed; 2200 dyehouse — dyeing and packing",
     "Cost = raw cost + dyeing + packing; cost per kilo = total ÷ finished kilos."],
    ["Dye update " + ar("تحديث الإضافات والتجهيز"), "1300 — added cost", "2200 dyehouse — added cost",
     "Reverses and re-posts the receipt with the new total."],
    ["Sale " + ar("فاتورة البيع"), "1100 (cash) or 1200 (credit) — total", "4100 — total",
     "Second entry: Dr 5100 / Cr 1300 at lot cost."],
    ["Customer return " + ar("مرتجع من العميل"), "4200 — total", "1100 or 1200 — total",
     "Second entry: Dr 1300 / Cr 5100 at lot cost."],
    ["Supplier return, raw " + ar("مرتجع للمورد — خام"), "2100 — value", "1310 — value", "Value = kilos × lot cost."],
    ["Supplier return, ready " + ar("مرتجع للمورد — جاهز"), "2100 — value", "1300 — value", "Value = kilos × lot cost."],
    ["Adjustment, decrease " + ar("تسوية نقص"), "5150 — value", "1300 — value", "Reason mandatory."],
    ["Adjustment, increase " + ar("تسوية زيادة"), "1300 — value", "5150 — value", "Reason mandatory."],
    ["Revaluation " + ar("إعادة تقييم المخزون"), "1300 (increase) or 5160 (decrease)",
     "5160 (increase) or 1300 (decrease)", "Difference between old and new cost × kilos."],
    ["Sample " + ar("عينة"), "5300 — cost", "1300 — cost", "Goods leave at cost."],
    ["Opening balance " + ar("رصيد افتتاحي"), "1300 / 1310 / treasury / customer — value",
     "3100 capital (or 2100 / 2200 for liabilities)", "One balanced entry per opening tab."],
    ["Warehouse transfer " + ar("تحويل بين المخازن"), "—", "—",
     "No accounting entry: value does not move between warehouses of the same company."],
    ["Dyehouse transfer " + ar("تحويل بين المصابغ"), "—", "—",
     "No accounting entry: the lot is still raw and at a dyehouse."],
    ["Cash receipt " + ar("سند قبض"), "1100 treasury (or 1120 for a cheque)", "1200 customer",
     "Cheque screens exist but are outside the current flow (section 12)."],
    ["Payment " + ar("سند صرف"), "2100 / 2200 / 3300 — amount", "1100 treasury", "Supplier discount posts to 4400."],
    ["Expense " + ar("مصروف"), "5400 or the expense type account", "1100 treasury", "—"],
])

# 6
h2("6. Stock effect of each document")
p("Stock is a ledger, not a single number: every movement is a row with a type, a document, a lot, a warehouse, "
  "kilos and pieces. A lot's balance in a warehouse is the sum of its movements. Negative stock is allowed only "
  "where the table says so.")
table(["Document", "Kilos and pieces", "Where it leaves / arrives", "Refusals"], [
    ["Raw purchase", "+ kilos, + pieces on a new raw lot", "Into the dyehouse named on the line; raw stock is held "
     "at the dyehouse, not in a warehouse", "Product required, kilos > 0, dyehouse required"],
    ["Ready purchase", "+ kilos, + pieces on a new ready lot", "Into the warehouse chosen on the document",
     "Product and colour required, kilos > 0"],
    ["Dye receipt", "− raw kilos at the dyehouse, + finished kilos and pieces in the warehouse",
     "The raw lot is consumed; the finished lot enters the chosen warehouse",
     "Finished > 0, finished ≤ raw, raw lot must be priced"],
    ["Warehouse transfer", "− from source, + to destination", "Same lot, or a new sub-lot when part of it moves",
     "Destination ≠ source, quantity ≤ available, lot must be priced"],
    ["Dyehouse transfer", "No quantity change", "The same raw lot is reassigned to another dyehouse",
     "Source ≠ destination"],
    ["Sale", "− kilos, − pieces", "Out of the chosen warehouse", "Lot must be ready or dyed, in that warehouse, "
     "with a selling price; overselling limited to 10 kg and drives the balance negative"],
    ["Customer return", "+ kilos, + pieces", "Back into the chosen warehouse, same lot and cost",
     "Cannot exceed what that customer bought of that lot, less what he already returned"],
    ["Supplier return, raw", "− kilos at the dyehouse", "Out of the dyehouse", "Cannot exceed what is still there"],
    ["Supplier return, ready", "− kilos, − pieces", "Out of the warehouse", "Cannot exceed available"],
    ["Stock adjustment", "± kilos and pieces", "Chosen warehouse", "Reason mandatory, decrease ≤ available"],
    ["Revaluation", "No quantity change", "—", "Writes a new cost per kilo for the chosen lots"],
    ["Sample", "− kilos, − pieces", "Out of the warehouse", "Cost posts to samples"],
    ["Opening balance", "+ kilos, + pieces or a money balance", "Chosen warehouse or the dyehouse tab",
     "One document per tab"],
])

# 7
h2("7. Pricing and costing, end to end")
h3("7.1 Who prices what")
table(["Pricing screen", "What it prices", "What it writes"], [
    ["Raw pricing " + ar("تسعير الخام"), "Saved raw purchase documents with no price",
     "The purchase line price and the raw lot's cost per kilo"],
    ["Ready pricing " + ar("تسعير الجاهز"), "Saved ready purchase documents with no cost, and documents whose lots "
     "have no selling price yet", "Two numbers per line: cost per kilo (read-only once set) and the selling price "
     "the owner types"],
    ["Dyehouse pricing " + ar("تسعير المصابغ"), "Saved dye receipts with no dyeing or packing rate",
     "A dyeing rate per kilo and a packing rate per piece; the lot cost per kilo is recomputed"],
])
p("An unpriced document posts nothing: no stock movement, no accounting entry, and the lot is not yet in the "
  "warehouse. The lot becomes visible when the document is priced.")
h3("7.2 How the cost per kilo accumulates")
p("The cost per kilo is never typed by the owner. It is built from every cost the lot carries, divided by the "
  "finished kilos:")
ul(["raw purchase cost = raw kilos × raw cost per kilo;",
    "+ dyeing cost = raw kilos × dyeing rate per kilo, one all-inclusive rate covering every stage of the "
    "dyeing;",
    "+ packing cost = pieces × packing rate per piece;",
    "+ any further preparation or addition added later through " + ar("تحديث الإضافات والتجهيز") + ";",
    "÷ finished kilos after the dyehouse loss."])
p("The dye receipt also asks whether the lot is received on the raw kilos or on the finished kilos after "
  "dyeing. Choosing the finished kilos is what makes the loss visible: the same total is divided by the smaller "
  "finished weight, so the cost per kilo rises. The dyeing rate itself is always charged on the raw kilos; the "
  "choice changes the finished kilos and therefore the divisor, not the quantity the rate is applied to.")
p("If a cost is added after the lot has entered the warehouse, the receipt is reversed and re-posted with the new "
  "total, and the lot's cost per kilo is updated. The cost never stays frozen at the receipt figure; an automated "
  "test asserts this. Section 12 states the accounting consequence of adding a cost after part of the lot has "
  "already been sold.")
h3("7.3 Selling price and profit")
p("The selling price per kilo is a second, separate number on the lot, set by the owner in ready pricing, and it "
  "is what the sales invoice and the customer return use. Profit on a sale is revenue at the selling price minus "
  "cost of goods sold at the cost per kilo, so a sale can show a margin.")
note("Default for old data: when the feature was introduced, existing lots received a selling price equal to their "
     "cost, so no historical invoice changed. New lots receive a selling price only when the owner sets one; until "
     "then the lot stays in the ready pricing queue and cannot be sold.")

# 8
h2("8. Screens, area by area")
p("The navigation tree has these areas: Main " + ar("الرئيسية") + ", Opening balances " + ar("الأرصدة الافتتاحية") +
  ", Codes " + ar("التكويد") + ", Raw store " + ar("مخزن الخام") + ", Ready store " + ar("مخزن الجاهز") +
  ", Planning " + ar("التخطيط") + ", Reports " + ar("التقارير") + ", Settings " + ar("الإعدادات") + ".")
h3("8.1 Codes " + ar("التكويد"))
p("Ten maintenance screens: products and colours " + ar("الأصناف والألوان") + ", suppliers " + ar("الموردون") +
  ", customers " + ar("العملاء") + ", warehouses " + ar("المخازن") + ", dyehouses " + ar("المصابغ") +
  ", branches " + ar("الفروع") + ", sales representatives " + ar("مناديب البيع") + ", treasuries " + ar("الخزائن") +
  ", expense types " + ar("أنواع المصروفات") + " and partners " + ar("الشركاء") + ". Each is a list plus a form. "
  "A code may be typed or generated; a code already used is refused with a message naming the record that owns "
  "it. Customers and suppliers created on the fly from an invoice are created here too, with the typed code.")
h3("8.2 Raw store " + ar("مخزن الخام"))
table(["Screen", "Purpose and key fields", "Refusals"], [
    ["Raw purchase " + ar("أمر شراء خام"), "Records raw fabric bought and sent to a dyehouse. Date, supplier, "
     "dyehouse, external number, notes, lines of product / kilos / pieces. No prices here.",
     "Product required, kilos > 0, dyehouse required"],
    ["Supplier return, raw " + ar("مرتجع للمورد — خام"), "Sends raw fabric back from the dyehouse. Date, supplier, "
     "dyehouse, lot, kilos, pieces. Value computed from lot cost, never typed.",
     "Quantity above what is still at the dyehouse; lot not yet received"],
    ["Raw finishing transfer " + ar("تحويل الخام لاستكمال التجهيز"), "Moves a raw lot between dyehouses or to a "
     "finishing house before receipt.", "Same dyehouse on both sides"],
    ["Stock adjustment " + ar("تسوية المخزون"), "Corrects a counted difference. Date, warehouse, kind, reason "
     "(mandatory), reason detail, notes, lot, kilos, pieces, cost from the lot.",
     "Reason required, detail required for 'other', decrease above available"],
    ["Warehouse transfer " + ar("تحويل بين المخازن"), "Moves a lot, or part of it, between warehouses at the same "
     "cost; part of a lot becomes a sub-lot.", "Same warehouse, quantity above available"],
    ["Sales invoice " + ar("فاتورة البيع"), "Sells finished fabric. Date, customer (choose or type a new name), "
     "customer code, representative, payment (cash/credit), warehouse, invoice number, notes, lot, kilos, pieces. "
     "The price comes from the lot and is not typed.",
     "Customer required, lot not in that warehouse, lot without selling price, pieces zero, overselling beyond 10 kg"],
    ["Customer return " + ar("مرتجع من العميل"), "Takes goods back into the same lot at the same cost; the customer "
     "may be typed on the spot.", "Quantity above what that customer bought, lot without selling price"],
    ["Stock revaluation " + ar("إعادة تقييم المخزون"), "Rewrites the cost per kilo of chosen lots and posts the "
     "difference. Date, warehouse, notes, new cost per line.", "Nothing to revalue"],
    ["Lot data update " + ar("تحديث بيانات لوط"), "Edits notes, internal description and colour. On a raw lot the "
     "colour list is disabled with a note that colour is decided after the lot returns from the dyehouse.",
     "Colour on a raw lot is refused by the database itself"],
])
h3("8.3 Ready store " + ar("مخزن الجاهز"))
p("The ready store repeats sales, customer return, adjustment, warehouse transfer and revaluation, and adds the "
  "dyeing screens:")
table(["Screen", "Purpose and key fields", "Refusals"], [
    ["Ready purchase " + ar("أمر شراء منتج جاهز"), "Bought-finished fabric entering a warehouse. Date, supplier, "
     "warehouse, external number, notes, lines of product / colour / kilos / pieces.",
     "Colour required, kilos > 0"],
    ["Supplier return, ready " + ar("مرتجع للمورد — جاهز"), "Returns finished fabric to the supplier. The cost per "
     "kilo is shown read-only from the lot; value = kilos × that cost.", "Quantity above available"],
    ["Dye receipt " + ar("استلام من المصبغة"), "Receives a lot back from the dyehouse. Date, dyehouse, warehouse, "
     "external number, notes, whether it is received on the raw kilos or on the finished kilos, lot, raw kilos, "
     "finished kilos, pieces, colour. Cost is computed.",
     "Finished > raw, raw lot not priced, colour required"],
    ["Dye update " + ar("تحديث الإضافات والتجهيز"), "Adds packing, additions or finishing cost to a priced receipt; "
     "reverses and re-posts the entry and updates the lot cost.",
     "Receipt not priced, cost type required, amount > 0"],
    ["Dyehouse transfer " + ar("تحويل بين المصابغ"), "Moves a raw lot between dyehouses before receipt.",
     "Same dyehouse on both sides"],
])
h3("8.4 Opening balances " + ar("الأرصدة الافتتاحية"))
p("A separate area with eight tabs: finished stock in warehouses, raw in warehouses, raw at dyehouses, customer "
  "debt, supplier balances, dyehouse balances, treasury balances and partner balances. Stock tabs take product, "
  "colour (disabled for raw), warehouse, kilos, pieces and an optional cost; money tabs take a party and an "
  "amount. Each saved document posts one balanced opening entry against capital. The area also contains the Excel "
  "import " + ar("الاستيراد من Excel") + ": a template per type, a preview with checks, then one confirming "
  "transaction.")
h3("8.5 Cash, cheques and expenses")
p("Receipt " + ar("سند قبض") + ", payment " + ar("سند صرف") + ", expense " + ar("مصروف") + ", partner withdrawal "
  + ar("مسحوبات شريك") + " and cheques " + ar("الشيكات") + ". The cheque screens are implemented and post through "
  "1120, but they are outside the owner's current flow: he confirmed on 24 December 2026 that payment is cash and "
  "credit only for now and that cheques are revisited in a later update. Nothing was removed.")
h3("8.6 Planning " + ar("التخطيط"))
p("Order planning " + ar("تخطيط الأوامر") + " records a customer order with product, colour, kilos and pieces, and "
  "can prefill a sales invoice from the order. Samples " + ar("العينات") + " issues fabric to a customer and posts "
  "its cost to 5300.")
h3("8.7 Reports " + ar("التقارير"))
p("The stock and value reports live only here, once each, and each carries a filter for All " + ar("الكل") + " / "
  "Ready " + ar("الجاهز") + " / Raw " + ar("الخام") + ":")
table(["Report", "What it computes", "Source"], [
    ["Stock by lot " + ar("رصيد المخزن باللوط"), "Kilos, pieces, cost per kilo and value for every lot; for raw "
     "lots the location is the dyehouse", "Stock movements + lot cost"],
    ["Stock by product " + ar("رصيد المخزن مجمّع"), "The same totals grouped by product and colour, without lots",
     "Stock movements + lot cost"],
    ["Stock value " + ar("قيمة المخزن"), "Every lot at cost, with the movement history of that cost: purchase, dye "
     "receipt, revaluation", "Lot cost + its source documents"],
    ["Lot card " + ar("كارت اللوط"), "One lot's full history: purchases, transfers, dyeing, sales, returns, "
     "adjustments", "All movements of the lot"],
    ["Financial statements " + ar("القوائم المالية"), "Trial balance, income statement and balance sheet",
     "Journal entries"],
    ["Account and warehouse statements " + ar("كشوف الحساب والمخازن"), "Statement per customer, supplier, dyehouse, "
     "representative or warehouse", "Documents + journal"],
    ["Extra reports " + ar("التقارير الإضافية"), "27 reports listed in the appendix: profitability per customer, "
     "dyeing summary, waste, payment methods, order tracking, adjustments, material card, sales volume, shortages, "
     "incoming and outgoing detail and summaries, transfers, opening balances", "Documents + movements"],
])

# 9
h2("9. Worked example 1 — a full cycle")
p("All figures in Egyptian pounds. One product, cotton, one dyehouse.")
table(["Step", "Document", "Quantity", "Money", "Stock effect", "Entry"], [
    ["1", "Raw purchase, supplier A", "100 kg, 10 pieces", "price not set yet", "none (unpriced)", "none"],
    ["2", "Raw pricing", "—", "50.00/kg → 5,000.00", "100 kg at dyehouse D", "Dr 1310 5,000 / Cr 2100-A 5,000"],
    ["3", "Dyehouse transfer", "100 kg", "—", "lot reassigned to dyehouse D2", "none"],
    ["4", "Dye receipt, 90 kg finished, 9 pieces", "−100 raw, +90 finished",
     "5,000 + 100×20 dyeing 2,000 + 9×10 packing 90 = 7,090.00", "90 kg and 9 pieces in warehouse 1",
     "Dr 1300 7,090 / Cr 1310 5,000 / Cr 2200-D2 2,090"],
    ["5", "Cost per kilo after receipt", "—", "7,090 ÷ 90 = 78.7778", "—", "—"],
    ["6", "Dye update, finishing 900", "—", "7,990.00 → 88.7778/kg", "no quantity change",
     "receipt reversed and re-posted: Dr 1300 7,990 / Cr 1310 5,000 / Cr 2200-D2 2,990"],
    ["7", "Ready pricing", "—", "cost 88.7778 computed, selling price typed 120.00", "—", "—"],
    ["8", "Sale to customer B, credit", "−30 kg, −3 pieces", "revenue 30 × 120 = 3,600.00",
     "warehouse 1 loses 30 kg", "Dr 1200-B 3,600 / Cr 4100 3,600; Dr 5100 2,663.33 / Cr 1300 2,663.33"],
    ["9", "Customer return, 5 kg", "+5 kg, +1 piece", "600.00 at the selling price", "warehouse 1 gains 5 kg",
     "Dr 4200 600 / Cr 1200-B 600; Dr 1300 443.89 / Cr 5100 443.89"],
])
p("Result: the lot carries 65 kg and 7 pieces in warehouse 1 (90 − 30 + 5). Revenue on the invoice was 3,600.00 "
  "and cost of goods sold 2,663.33, a gross margin of 936.67 before the return; the return reduces revenue by "
  "600.00 and cost by 443.89, so the net margin on the pair is 780.56.")

# 10
h2("10. Worked example 2 — cost accumulation and profit")
h3("10.1 Accumulation")
p("The same raw-to-dyed lot as section 9, broken down into its components. Dyeing is charged on the raw kilos; "
  "packing on the pieces.")
table(["Component", "Calculation", "Amount"], [
    ["Raw cost", "100 kg × 50.00", "5,000.00"],
    ["Dyeing", "100 kg × 20.00", "2,000.00"],
    ["Packing", "9 pieces × 10.00", "90.00"],
    ["Receipt total", "—", "7,090.00"],
    ["Finished kilos", "100 − 10 kg loss", "90 kg"],
    ["Cost per kilo at receipt", "7,090 ÷ 90", "78.7778"],
    ["Finishing added later", "one update line", "900.00"],
    ["New total", "7,090 + 900", "7,990.00"],
    ["New cost per kilo", "7,990 ÷ 90", "88.7778"],
])
h3("10.2 Profit")
table(["Line", "Calculation", "Amount"], [
    ["Cost per kilo", "computed", "100.00"],
    ["Selling price per kilo", "set by the owner", "160.00"],
    ["Quantity sold", "—", "10 kg"],
    ["Revenue", "10 × 160", "1,600.00"],
    ["Cost of goods sold", "10 × 100", "1,000.00"],
    ["Gross profit", "1,600 − 1,000", "600.00"],
])
note("The profit table above is a second, separate lot: a ready purchase at 100.00 per kilo, sold at 160.00. It "
     "is the one asserted in the automated test <code>test_profit_split.py</code> — revenue 1,600.00, cost of "
     "goods sold 1,000.00, profit 600.00. The accumulation table in 10.1 is the raw-to-dyed lot of section 9 from "
     "the same test file, at 78.7778 per kilo after the dye receipt rising to 88.7778 after the 900.00 addition. "
     "The two lots are unrelated and their numbers should not be compared with each other.")

# 11
h2("11. Validations and refusals in the reviewer's terms")
table(["Situation", "What the program does", "Message (Arabic as shown)"], [
    ["Selling from a lot with no selling price", "Refuses the line and names the pricing screen that applies to "
     "that lot (raw pricing for a raw lot not yet dyed, ready pricing otherwise)",
     ar("اللوط … لسه ما اتحددش سعر بيعه. سعّره من شاشة") + " + "
     + ar("تسعير الخام") + " (raw lot never dyed) or " + ar("تسعير الجاهز") + " (lot back from the dyehouse) + " + ar("الأول، وبعد كده ابيعة")],
    ["Selling a raw lot", "Refuses: raw fabric is never sold before dyeing", ar("اللوط … خام ولسه ما اتصبغش")],
    ["Selling a lot that is not in the chosen warehouse", "Refuses", ar("اللوط مش في المخزن المختار")],
    ["Overselling", "Allows up to 10 kg above availability and drives the balance negative; beyond that refuses",
     ar("المتاح في اللوط … والمسموح زيادة 10 كيلو بس")],
    ["Selling with pieces zero", "Refuses", ar("اكتب العدد")],
    ["Pricing a line at zero", "Refuses; a blank line is allowed, zero is not", ar("السعر لازم يكون أكبر من صفر")],
    ["Returning more than the customer bought", "Refuses and states the remaining quantity",
     ar("اللي اتباع من اللوط … للعميل ده")],
    ["Returning a lot with no selling price", "Refuses and names the pricing screen", "as above"],
    ["Adjustment without a reason", "Refuses", ar("اختار السبب")],
    ["Adjustment decrease above available", "Refuses", ar("النقص أكبر من المتاح")],
    ["Colour on a raw lot", "Refused by the screen and by a database constraint",
     ar("اللون بيتحدد بعد رجوع اللوط من المصبغة")],
    ["Two customers with the same code", "Refuses and names the customer who owns the code",
     ar("الكود مستخدم قبل كده")],
    ["Duplicate customer name", "Attaches to the existing customer instead of creating a second one", "—"],
    ["Document dated inside the locked period", "Refuses", ar("التاريخ مقفول")],
    ["User without the price flag opening a pricing screen", "Refuses", ar("محتاج صلاحية «يشوف الأسعار»")],
    ["Cancelling a document", "Reverses its entries; nothing is deleted", "—"],
])

# 12
h2("12. Open points, decisions and untested areas")
p("Stated plainly, so the reviewer knows what to challenge:")
ul(["<b>Windows package not executed on Windows.</b> It was assembled from official Windows components (embedded "
    "Python 3.10, PySide6 wheels, PostgreSQL 16 binaries) on Linux. The first run on a Windows machine is its "
    "first real test; the program writes a startup log to %LOCALAPPDATA%\\AlGehanyTex\\startup.log.",
    "<b>Label printing not tested on hardware.</b> The 10 × 7 cm label needs a custom paper size of 100 × 70 mm "
    "with zero margins in the printer driver, otherwise the label is cropped. Barcode scanning was not tested with "
    "a real scanner.",
    "<b>Cheques.</b> Implemented but outside the current flow. Decision of 24 December 2026: cash and credit only "
    "for now.",
    "<b>Payment methods.</b> The invoice offers exactly two: cash " + ar("نقدي") + " and credit " + ar("آجل") + ".",
    "<b>Two transfer screens share one document log.</b> " + ar("تحويل بين المصابغ") + " and "
    + ar("تحويل الخام لاستكمال التجهيز") + " post the same document type; they differ in intent, not in record.",
    "<b>Duplicate menu entries are intentional.</b> Sales, customer return, adjustment, revaluation and warehouse "
    "transfer appear in both the raw and the ready tree. Decision of 24 December 2026: leave them in both.",
    "<b>Wide tables scroll horizontally.</b> Decision of 24 December 2026: readability wins over fitting everything "
    "on one screen, so columns are not dropped and the font is not reduced.",
    "<b>A sale with pieces zero and kilos above zero is refused.</b> The owner decided on 18 December 2026 that "
    "it is refused in a sale exactly as in a purchase; the earlier draft line that allowed it was superseded, and "
    "an automated test covers the refusal.",
    "<b>Cost source for bought-finished fabric.</b> For a ready purchase the price typed in ready pricing is the "
    "purchase cost; the selling price is a separate field. The reviewer should confirm this matches practice.",
    "<b>Unpriced lots are visible but cannot be sold.</b> Decision of 24 December 2026: a lot exists from the "
    "moment it is created; only selling waits for the price.",
    "<b>The raw dyehouse transfer allows an unpriced lot.</b> Deliberate: a lot sent to the wrong dyehouse must be "
    "correctable before pricing.",
    "<b>No month-end close.</b> Only a single lock date exists; there is no period-by-period close.",
])

# 13
h2("13. Appendix — document tables and file layout")
table(["Area", "Database table", "Sequence for the automatic number"], [
    ["Raw purchase", "purchases (kind = raw)", "purchases_sys_no_seq"],
    ["Ready purchase", "purchases (kind = ready)", "purchases_sys_no_seq"],
    ["Dye receipt", "dye_receipts", "dye_receipts_sys_no_seq"],
    ["Sale", "sales_invoices", "sales_invoices_sys_no_seq"],
    ["Customer return", "returns_customer", "returns_customer_sys_no_seq"],
    ["Supplier return", "returns_supplier", "returns_supplier_sys_no_seq"],
    ["Warehouse transfer", "transfers", "transfers_sys_no_seq"],
    ["Dyehouse transfer", "dye_transfers", "dye_transfers_sys_no_seq"],
    ["Adjustment", "adjustments", "adjustments_sys_no_seq"],
    ["Revaluation", "revaluations", "revaluations_sys_no_seq"],
    ["Sample", "samples", "samples_sys_no_seq"],
    ["Receipt / payment / expense", "receipts / payments / expenses", "their own sequences"],
    ["Opening balance", "opening_docs", "opening_docs_sys_no_seq"],
])
p("For a reviewer who wants to check a rule against the code: <code>app/services/</code> holds the business rules "
  "and the accounting entries (<code>entries.py</code>), <code>app/repos/</code> the SQL, <code>app/ui/</code> the "
  "screens, <code>app/migrations/</code> the schema history, <code>tests/</code> the automated checks. The "
  "specification documents are in <code>docs/</code>.")
h3("13.1 Extra reports")
table(["Report (Arabic as in the program)", "What it shows"], [
    [ar("أرباح كل عميل"), "Revenue, cost and margin per customer over a period"],
    [ar("الصباغة والتجهيز مجمع - مصبغة"), "Dyeing and packing cost per dyehouse"],
    [ar("الهالك"), "Weight lost at the dyehouse, in kilos and value"],
    [ar("طرق الدفع"), "Sales split between cash and credit"],
    [ar("متابعة الطلبات مفصل") + " / " + ar("متابعة الطلبات مجمع - عميل"), "Order tracking, detailed and per customer"],
    [ar("تسويات المخازن"), "All adjustment documents with reason and value"],
    [ar("كارت الخامة"), "Movement history per product"],
    [ar("حجم المبيعات"), "Sales volume in kilos, pieces and value"],
    [ar("قيمة النواقص"), "Shortages and their value"],
    [ar("الوارد مفصل (بالقيمة)"), "Purchases in detail and valued; the same data is also available grouped by supplier or warehouse"],
    [ar("البيع مفصل - عميل") + " / " + ar("البيع مجمع - عميل"), "Sales detail and net-of-return summaries"],
    [ar("المرتجع مفصل - عميل") + " / " + ar("المرتجع مجمع - عميل"), "Customer returns detail and summary"],
    [ar("مرتجع للمورد (خام وجاهز)"), "Supplier returns of both kinds"],
    [ar("النقل بين المخازن"), "Warehouse transfers"],
    [ar("البيع مفصل - طرق دفع"), "Sales by payment method"],
    [ar("التسوية مجمع - مخزن"), "Adjustments grouped by warehouse"],
    [ar("الصباغة والتجهيز مفصل - مصبغة"), "Dyeing in detail per dyehouse"],
    [ar("الرصيد الافتتاحي مفصل / مجمع"), "Opening balances in detail and grouped, for finished and raw stock"],
])

body = "\n".join(S)
TOC = """<ol class="toc">
<li>Purpose of this document</li><li>The business the system models</li>
<li>Users, roles, permissions and price visibility</li><li>Document numbering, saving and the period lock</li>
<li>Chart of accounts and posting rules</li><li>Stock effect of each document</li>
<li>Pricing and costing, end to end</li><li>Screens, area by area</li>
<li>Worked example 1 — a full cycle</li><li>Worked example 2 — cost accumulation and profit</li>
<li>Validations and refusals</li><li>Open points, decisions and untested areas</li><li>Appendix</li></ol>"""

doc = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><style>{CSS}</style></head><body>
<div class="cover">
<div style="font-size:11pt;color:#4a6572">AlGehany Tex — fabric wholesale system</div>
<h1>System Review Document</h1>
<div class="sub">Screens, rules, stock effects, accounting entries, costing and reports</div>
<div class="sub">Prepared for an accounting and operations review</div>
<div class="meta">Repository <code>febric-erp</code> · branch <code>main</code> · commit <code>385a100</code><br>
24 December 2026</div>
</div>
<div class="newpage"></div>
<h2 style="margin-top:0">Contents</h2>
{TOC}
<div class="newpage"></div>
{body}
</body></html>"""

pathlib.Path("/downloads/review_doc/review.html").write_text(doc, encoding="utf-8")
print("html written", len(doc))
