"""الكشوف: الموردين والمصابغ والعملاء والمناديب والمخازن."""

from app.repos import codes, reports as repo, stock


def suppliers_list():
    return codes.suppliers()


def dyehouses_list():
    return codes.dyehouses()


def customers_list():
    return codes.customers()


def reps_list():
    return codes.reps()


def warehouses_list():
    return codes.warehouses()


def supplier_statement(supplier_id):
    return repo.supplier_statement(supplier_id)


def dyehouse_statement(dyehouse_id):
    return repo.dyehouse_statement(dyehouse_id)


def customer_statement(customer_id):
    return repo.customer_statement(customer_id)


def rep_statement(rep_id):
    return repo.rep_statement(rep_id)


def warehouse_movements(warehouse_id):
    return repo.warehouse_movements(warehouse_id)


def warehouse_stock(warehouse_id):
    return stock.warehouse_stock(warehouse_id)
