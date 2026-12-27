/// Pharmacy counter billing (`/pharmacy/*`, M9.1) for the mobile app.
///
/// Online only. The server owns stock (FEFO batch allocation), prices,
/// GST and the tax invoice; a sale is sent once with an `Idempotency-Key`
/// so a retry after a dropped connection can never bill twice.
library;

import 'client.dart';
import 'transport.dart';

extension PharmacyApi on HmsClient {
  /// `GET /pharmacy/products?q=` — products with on-hand stock.
  Future<List<Map<String, dynamic>>> searchProducts(
    String q, {
    String? branchId,
    int limit = 20,
  }) async {
    final query = StringBuffer('q=${Uri.encodeQueryComponent(q)}&limit=$limit');
    if (branchId != null) query.write('&branch_id=$branchId');
    return _list(
      await request('GET', '/pharmacy/products?$query'),
      '/pharmacy/products',
    );
  }

  /// `GET /pharmacy/stock/batches?drug_id=` — first page of a product's
  /// batches (used to find a batch number for [lookupProduct]).
  Future<Map<String, dynamic>> listBatches(
    String drugId, {
    String? branchId,
    int limit = 1,
  }) => requestMap(
    'GET',
    '/pharmacy/stock/batches?drug_id=$drugId&limit=$limit'
        '${branchId == null ? '' : '&branch_id=$branchId'}',
  );

  /// `GET /pharmacy/lookup?code=` — product + sellable batches with the
  /// server-resolved unit price (MRP / selling price / margin).
  Future<Map<String, dynamic>> lookupProduct(String code, {String? branchId}) =>
      requestMap(
        'GET',
        '/pharmacy/lookup?code=${Uri.encodeQueryComponent(code)}'
            '${branchId == null ? '' : '&branch_id=$branchId'}',
      );

  /// `GET /pharmacy/settings` (round-to-rupee, discount limit).
  Future<Map<String, dynamic>> pharmacySettings() =>
      requestMap('GET', '/pharmacy/settings');

  /// `POST /pharmacy/sales` — returns the server's `SaleOut`.
  Future<Map<String, dynamic>> createSale(
    Map<String, dynamic> body, {
    required String idempotencyKey,
  }) async {
    final json = await request(
      'POST',
      '/pharmacy/sales',
      body: body,
      extraHeaders: {'Idempotency-Key': idempotencyKey},
    );
    if (json is! Map<String, dynamic>) {
      throw ApiException(200, 'Unexpected response shape for /pharmacy/sales');
    }
    return json;
  }

  /// `GET /pharmacy/sales` — newest first.
  Future<Map<String, dynamic>> listSales({int limit = 30, int offset = 0}) =>
      requestMap('GET', '/pharmacy/sales?limit=$limit&offset=$offset');

  /// `GET /pharmacy/sales/{id}` — the full tax invoice.
  Future<Map<String, dynamic>> getSale(String invoiceId) =>
      requestMap('GET', '/pharmacy/sales/$invoiceId');
}

List<Map<String, dynamic>> _list(Object? json, String path) {
  if (json is! List) {
    throw ApiException(200, 'Unexpected response shape for $path');
  }
  return json.whereType<Map<String, dynamic>>().toList();
}
