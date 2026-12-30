# TeknoArcade's IGDB server

A Cloudflare Worker (free plan) that holds the IGDB key, so the app doesn't have to. It only answers the questions
`teknoarcade/igdb.py` asks: change both together. Answers are kept for a week (lists) or a month (games).

    cd igdb-server
    npx wrangler login
    npx wrangler deploy                          # makes the CACHE storage, prints the address
    npx wrangler secret put IGDB_CLIENT_ID
    npx wrangler secret put IGDB_CLIENT_SECRET   # typed there only: never in this repository, a chat or a log

Then put the address in `SERVER` in `teknoarcade/igdb.py`. `node igdb-server/test.mjs` tries it with made-up answers.
