> Aggiornamento 23 novembre 2026: Stripe configurato e collaudato in test per mensile, semestrale e annuale; 124 test passati. Vedere [PRICING.md](PRICING.md) e [evidenze](reports/billing-verification-2026-11-23.json). Le sezioni seguenti sono lo storico precedente.

> Aggiornamento 17 novembre 2026: Basic ora include le prove di Crea rosa e Valuta rosa; prezzo e otto soglie sono configurabili. Vedere [rilascio corrente](reports/basic-metrics-lineups-release-2026-11-17.md). Le note seguenti documentano la situazione precedente.


# Basic / Premium handoff

## Stato corrente — 17 novembre 2026

Integrazione completata in main.py, router squadre e interfaccia comune. Migrazioni
035/036 applicate al database locale. Basic: 3 analisi/giorno, 7 identità Forma
fisse tra filtri e modelli, 7 affari, una partita Probabili. Gli errori del calcolo
rimborsano la singola prenotazione; anche i risultati in cache consumano la quota.
Premium/admin superano i limiti; rose salvate richiedono Premium e proprietà.
Banner, badge, upgrade e /premium verificati nel browser per tre ruoli; nessun
errore JavaScript, nessun overflow alle larghezze 390/1440 nelle viste collaudate.
332 test passati, inclusi 8 test di integrazione dei piani nell’app via ASGI.
Stripe non configurato: acquisto disabilitato con spiegazione, nessun pagamento.
Vedere WORK_STATUS.md per configurazione e attività restanti.

Le sezioni seguenti conservano il contratto iniziale e le verifiche dei componenti;
le attività di integrazione indicate come richieste sono ora completate.

## Billing agent contract (2026-11-16)
Owned files created: migration 035_billing_entitlements.sql, services billing_service.py / entitlement_service.py, web/billing_routes.py, static/premium.html / premium.js; auth_service.py enhanced to resolve billing plan on each request. No edits to main.py, app.js, index.html, styles.css or probable_lineup_consensus_service.py.

Confirmed limits: 3 analysis requests/day, midnight Europe/Rome; 7 Forma players; 7 Affari/Plusvalenze; 1 Probabili fixture. Other statistics have NO new limits. Frontend should show "2 analisi su 3 disponibili oggi" and inline upgrade CTA after previews. Admin bypasses limits; suspended tokens resolve to None. Existing explicit pro/premium plans remain manual administrator grants. New registrations default basic.

### REQUIRED main.py integration
1. Import EntitlementService and billing router; app.include_router(billing_router).
2. Public API exemption: EXACT path /api/billing/webhook only (POST); webhook route validates signature independently. Do NOT exempt entire /api/billing prefix.
3. Add /api/billing/checkout and /api/billing/portal to allowed_user_writes for Basic. They require independently authenticated user + Origin matching BILLING_PUBLIC_URL. Keep imports/admin mutations restricted as before.
4. Existing account premium checks can use EntitlementService.is_premium(user). Return entitlements=EntitlementService.account(user) from account or use GET /api/account/entitlements. Auth now returns effective plan basic/premium, source plan preserved as stored_plan. Admin edits must accept basic in allowed_plans and use stored_plan for editing manual grants (avoid converting billed accounts into permanent grants).
5. Analysis endpoint: add Request parameter, invoke consume_analysis(request.state.user) BEFORE any shared cache return/service call. Attach returned usage as entitlement_usage to a COPIED response. Basic cannot bypass with cache hits or query variation. Final behavior reserves before computation and refunds a failed computation exactly once.
6. Canonical preview BEFORE client filters/sort/limit/page: obtain COMPLETE default ranking per season, copy with preview(user, payload, feature). Feature names player_form/deals/probable_lineups, default rows_key='rows', use rows_key='fixtures' for Probabili. Apply allowed filters/sort/page to visible subset only. Do not slice a filtered result, or each query reveals another seven.
7. Forma: gate BOTH /api/player-form and /api/player-form/serie-a from same canonical identity selection, or choose one authoritative ranking and enforce IDs across both. Inspect service payload keys before calling preview. Other stats remain full access as requested; avoid feeding alternate Forma models into frontend paywall.
8. Affari: canonical call deals(season, limit=1000), preview deals then requested limit/sort/filters. Forecast /api/fantacalcio/forecast/{external_player_id}: require_preview_identity(user, canonical_deals_rows, external_player_id, 'deals', actual_id_key) BEFORE forecast. Raw quotations/statistics are intentionally unrestricted, but forecast/derived deals responses must use selected IDs.
9. Probabili: select same first fixture from canonical cache before all team/match queries; preview with rows_key='fixtures'. /api/probable-lineups?refresh=true must be rejected for non-admin (403), otherwise GET bypasses admin refresh restriction. For non-admin cache miss return unavailable rather than trigger network refresh if policy requires no user initiated downloads.
10. Saved squads GET and mutations/optimize/evaluate/target-suggestions require Premium too. Basic write middleware alone leaves GET leak. Add router dependency to squad paths that require premium, preserving owner checks. Pool /players may remain full (ordinary statistics); separate any restricted recommendation views.

### UI integration in common files owned by primary agent
- Add Premium nav/link href=/premium and CTA after each preview.
- Fetch /api/account/entitlements, render analysis remaining/limit; refresh after analysis or quota 403.
- Structured 403 detail is {code:'premium_required',feature,message,upgrade_url,limit}; avoid displaying [object Object].
- Respect response entitlement {locked,visible,total,upgrade_url}; do NOT put complete rows in DOM/data attrs and only blur them.
- Premium page is standalone and uses shared stylesheet + scoped inline styling; no price invented.
- checkout success query never grants access; page reads confirmed entitlement.

### Configuration (no values in output)
STRIPE_SECRET_KEY, STRIPE_PRICE_ID, STRIPE_WEBHOOK_SECRET, BILLING_PUBLIC_URL (canonical HTTPS origin only).
Server pins Stripe-Version 2025-06-30.basil; webhook snapshot events: customer.subscription.created/updated/deleted, invoice.paid/payment_failed, checkout.session.completed.
Configure Stripe customer portal separately. Portal changes trigger subscription webhooks.
Billing is unavailable with missing configuration. No real checkout/payment/download has been run.
Webhook uses raw-body HMAC with 5 minute tolerance, serialized authoritative subscription fetch, customer+metadata+price binding and event idempotency. Expired/failed/canceled subscription denies billing grant. cancel_at_period_end retains access through current period.
References: https://docs.stripe.com/webhooks ; https://docs.stripe.com/billing/subscriptions/overview

## Final verification and integration status
- billing_regression_test.py: 26 offline tests PASS; includes ASGI HTTP authentication, unauthenticated/Basic/Premium/admin, suspended signed session, Origin rejection, invalid/expired signatures, replay suppression, authoritative status reconciliation, shared-cache immutability, preview identities, checkout reuse and delayed-webhook duplication guard.
- Python compilation PASS for billing_service.py, entitlement_service.py, auth_service.py, billing_routes.py and billing_regression_test.py; node --check app/web/static/premium.js PASS.
- Migration 035 executed twice in isolated PostgreSQL schema under a single transaction; Basic default migration, 3 successful daily consumes then 403, account remaining=0, active grant, expired and canceled revocation PASS. Transaction rolled back. Actual application's migration state was NOT changed.
- No provider HTTP requests, payments, new dependency installs or data downloads performed.
- Latest migration also stores checkout_session_id/url/expires_at; checkout reuses existing open session and checks provider subscriptions before creating another. Idempotency chains from previous session ID, including transaction retry. Billing GET requests use query parameters; webhook provider calls run in thread pool.
- Integration subsequently completed: main.py includes billing routes and entitlement guards; /premium is live and Basic restrictions have ASGI and browser verification.
- Migration 035 was subsequently applied to the local application database before restarting the integrated server.
- Services and router tests are isolated from main.py's startup scheduler (no imports/download side effects).
