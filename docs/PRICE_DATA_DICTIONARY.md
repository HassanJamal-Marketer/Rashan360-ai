# Rashan360 AI — Price Data Dictionary (Phase 4)

## Price Kinds (`price_observations.price_kind`)
- `PBS_MINIMUM` / `PBS_AVERAGE` / `PBS_MAXIMUM`: Official Pakistan Bureau of Statistics Weekly SPI surveyed market prices. Never treated as legal ceilings.
- `NOTIFIED_MAXIMUM`: Verified district notified maximum price (stored in `notified_price_rules` and linked `price_observations` only when authentic verified documents exist).
- `RETAILER_ADVERTISED`: Supermarket advertised price (Phase 5).
- `USER_REPORTED_QUOTATION`: Private neighborhood kiryana quote.
- `USER_CONFIRMED_RECEIPT`: User-confirmed checkout receipt observation.
- `DEMO_PRICE`: Strictly isolated synthetic demo fixture (`is_demo = true`).

## Freshness Statuses (`backend/app/services/freshness_service.py`)
- `current_for_source`: Weekly PBS <= 10 days old; daily/notified <= 3 days old.
- `aging`: Weekly PBS 11–21 days old; daily/notified 4–10 days old.
- `stale`: Weekly PBS > 21 days old; daily/notified > 10 days old.
- `unavailable`: No observations imported yet.
- `not_configured`: Source is candidate/unaudited or pending a future phase.
- `verification_required`: Unverified observation awaiting confirmation.
