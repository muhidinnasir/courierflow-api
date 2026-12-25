# Standard Operating Procedure: Failed Delivery Handling

## Purpose
This policy defines the required workflow whenever a courier cannot complete a delivery attempt.

## Required Steps
1. The courier transitions the shipment from `in_transit` to `failed_delivery` and records a clear reason note (recipient unreachable, incorrect address, or premise closed).
2. Within **2 hours**, the dispatcher verifies recipient availability and confirms the delivery address by phone.
3. For a **first failed attempt**, reschedule a re-delivery attempt and transition the shipment back to `in_transit`.
4. After **two consecutive failed attempts**, hold the parcel at the destination hub for recipient pickup or initiate return-to-sender authorization with the customer.

## Cancellation Rule
Couriers cannot cancel a shipment directly. Only customers (while `created` or `assigned`), dispatchers, or admins may cancel a shipment.
