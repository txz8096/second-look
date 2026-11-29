# Feedback inbox

A Cloudflare Worker that receives feedback from the report's Feedback form, keeps it in a private inbox, and emails one digest a week when something new arrived.

- `POST /v1/feedback` takes the form without sign-in. It accepts writes only, allows ten a minute from one address, caps images at 5 MB and checks that they're PNG, JPEG, WebP or GIF. Each draft has an id; a retry with the same id updates the entry instead of adding one.
- `/inbox` lists every entry with its screenshot. `/inbox/digest` previews the next digest. Both need a Cloudflare Access sign-in.
- The cron trigger runs Mondays at 16:00 UTC. With nothing new it sends nothing; otherwise one email, grouped by topic, with "Something broke · Blocks me" first and one link to the inbox.

Rows live in D1 (`schema.sql`), screenshots in a private R2 bucket. The Worker stores no IP addresses.

## Set up

Run these from this folder, signed in to Cloudflare (`npx wrangler login`).

1. `npm install`
2. `npx wrangler d1 create second-look-feedback`, paste the id into `wrangler.toml`, then `npm run db:remote`.
3. `npx wrangler r2 bucket create second-look-feedback-shots`. Leave public access off.
4. Email: turn on Email Routing for a domain you own, and verify the address that should get the digest. Then `npx wrangler secret put DIGEST_FROM` (an address on that domain) and `npx wrangler secret put DIGEST_TO` (the verified address).
5. `npm run deploy`. Note the URL it prints.
6. Access: in Zero Trust, add a self-hosted application for `<worker host>/inbox*` that allows only your email. Put the team domain (`<team>.cloudflareaccess.com`) and the application's audience tag in `ACCESS_TEAM_DOMAIN` and `ACCESS_AUD`, set `INBOX_URL` to `https://<worker host>/inbox`, and deploy again. Until both are set, the inbox refuses every request.
7. Put `https://<worker host>/v1/feedback` in the report template's `data-endpoint` (on `#fb`).

## Run it locally

```bash
npm install
npm run db:local
printf 'DEV_INBOX=1\n' > .dev.vars   # opens /inbox on localhost only
npx wrangler dev --port 8787 --test-scheduled
```

Then run `node tests/report-feedback.mjs` from the repo root. `curl "http://localhost:8787/__scheduled?cron=0+16+*+*+1"` runs the digest; without the email secrets it prints the digest to the log instead.
