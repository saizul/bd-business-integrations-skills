# Courier API overview (Pathao, Steadfast, RedX)

> Collected from the couriers' public merchant API documentation and widely used
> open-source client libraries as of late 2026. All three change paths and fields over
> time. Treat this as a map; confirm every URL, header, field and status value in the
> merchant panel's developer section before coding.

## Comparison

| | Pathao Courier | Steadfast | RedX |
| --- | --- | --- | --- |
| Auth | OAuth2 password grant: client id/secret + merchant username/password -> access token (long-lived) + refresh token | Static `Api-Key` and `Secret-Key` headers | Static token header (`API-ACCESS-TOKEN: Bearer <token>`) |
| Sandbox | Yes (separate host and test credentials) | Generally no public sandbox | Yes (sandbox host) |
| Geography | City -> zone -> area IDs (lookup endpoints) | Free-text address | Delivery area name + area ID (areas endpoint) |
| Create | Single and bulk order endpoints | `create_order`, bulk order endpoint | Create parcel endpoint |
| Track | Order info by consignment id; webhooks | Status by consignment id / invoice / tracking code; webhook | Track/info by tracking id; webhook |
| Extras | Price calculation, store list | Balance endpoint, return requests (check docs) | Pickup stores, parcel info |

## Pathao Courier (verify)

- Hosts: live `https://api-hermes.pathao.com`; sandbox `https://courier-api-sandbox.pathao.com`.
- Token: POST `/aladdin/api/v1/issue-token` with `client_id`, `client_secret`,
  `username`, `password`, `grant_type=password`; refresh with `grant_type=refresh_token`.
- Lookups: `/aladdin/api/v1/city-list`, `/aladdin/api/v1/cities/{city_id}/zone-list`,
  `/aladdin/api/v1/zones/{zone_id}/area-list`, stores `/aladdin/api/v1/stores`.
- Create: POST `/aladdin/api/v1/orders` with `store_id`, `merchant_order_id`,
  `recipient_name`, `recipient_phone`, `recipient_address`, `recipient_city`,
  `recipient_zone`, `recipient_area`, `delivery_type` (48 = normal, 12 = on-demand),
  `item_type` (1 = document, 2 = parcel), `item_quantity`, `item_weight`,
  `amount_to_collect`, `item_description`, `special_instruction`.
- Response: `consignment_id`, `order_status`, `delivery_fee`.
- Webhooks: configured in the merchant panel; events for order status changes. Check the
  docs for the signature/secret header and the integration-verification handshake.

## Steadfast (verify)

- Base URL: `https://portal.packzy.com/api/v1` (older docs: `portal.steadfast.com.bd`).
- Headers: `Api-Key`, `Secret-Key`, `Content-Type: application/json`.
- Create: POST `/create_order` with `invoice` (unique), `recipient_name`,
  `recipient_phone` (11 digits), `recipient_address`, `cod_amount`, `note`;
  bulk: POST `/create_order/bulk-order` (`data` array, limited batch size).
- Status: GET `/status_by_cid/{consignment_id}`, `/status_by_invoice/{invoice}`,
  `/status_by_trackingcode/{code}`; balance: GET `/get_balance`.
- Status values seen in docs: `pending`, `delivered_approval_pending`,
  `partial_delivered_approval_pending`, `cancelled_approval_pending`,
  `unknown_approval_pending`, `delivered`, `partial_delivered`, `cancelled`, `hold`,
  `in_review`, `unknown`.
- Webhook: delivery-status and tracking updates POSTed to your URL with a bearer token
  you configure; validate it.

## RedX (verify)

- Hosts: live `https://openapi.redx.com.bd/v1.0.0-beta`; sandbox `https://sandbox.redx.com.bd/v1.0.0-beta`.
- Header: `API-ACCESS-TOKEN: Bearer <token>`.
- Areas: GET `/areas` (optionally by post code or district).
- Create: POST `/parcel` with `customer_name`, `customer_phone`, `delivery_area`,
  `delivery_area_id`, `customer_address`, `merchant_invoice_id`,
  `cash_collection_amount`, `parcel_weight` (grams), `value`, `instruction`,
  optional `pickup_store_id`, `parcel_details_json`.
- Track: GET `/parcel/track/{tracking_id}`; details: GET `/parcel/info/{tracking_id}`.
- Webhook payload (typical): `tracking_number`, `timestamp`, `status`, `message_en`,
  `message_bn`, `invoice_number`.

## Status mapping template

| Your status | Pathao (examples) | Steadfast | RedX (examples) |
| --- | --- | --- | --- |
| booked | Pending, Pickup Requested | pending, in_review | ready-for-delivery |
| in_transit | Picked, In Transit, At Sorting Hub | (pending while moving) | delivery-in-progress |
| delivered | Delivered | delivered | delivered |
| partial | Partial Delivery | partial_delivered | (check docs) |
| returned | Return, Returned to Merchant | cancelled | returned / agent-returning |
| hold | On Hold | hold | hold |

Fill the table from the courier's current docs and keep it in code as data, with an
"unknown" fallback that alerts instead of crashing.

## COD settlement concepts

- Collected amount: cash the rider took (can be less than COD on partial delivery).
- Delivery charge: per parcel by weight and zone; return charge may apply on returns.
- COD charge: commonly a percentage of collected cash (contract-specific).
- Payout: collected - delivery charge - COD charge (- adjustments). Negative for returns.
- Payout method: bank transfer or mobile wallet, weekly/daily; reconcile the deposit too.
