# Market Data in Plain English

This page explains how FinAlly gets live stock prices. It is written for beginners. The full technical details are in `MARKET_INTERFACE.md`, `MARKET_SIMULATOR.md` and `MASSIVE_API.md`.

## The big idea

The app needs a fresh price for every stock on screen, a few times a second. Those prices can come from two places:

- **The simulator** (the default). It makes up realistic prices on your own computer. No account, no internet, no cost.
- **Massive** (optional). A paid service, formerly called Polygon.io, that gives real market prices.

The app picks one when it starts. If a `MASSIVE_API_KEY` is set in the `.env` file, it uses Massive. If not, it uses the simulator. To switch, you change the key and restart.

## The price board (the "cache")

Whichever source is running, it writes its prices onto one shared board in memory, called the **price cache**. For each stock the board holds three things: the latest price, the price just before it, and when it was updated.

Everything else in the app only reads from this board:

- the live price stream to the browser
- the portfolio value
- the price used when you buy or sell
- the AI assistant's view of your portfolio

None of these parts know or care whether the prices are real or simulated. That is the whole point of the design.

## How the simulator makes prices

Every half second, it nudges each price up or down by a small random amount. Most nudges are about one cent, so prices wiggle like real ones. A few extra rules make it feel real:

- **Prices can never go below zero.**
- **Some stocks are jumpier than others.** Tesla moves a lot. Visa and JPMorgan are calm.
- **Related stocks move together.** Tech stocks tend to rise and fall as a group, and so do the banks.
- **Now and then, a stock jumps 2–5% at once**, like a news event. With ten stocks, this happens somewhere about once a minute.

Each stock starts from a realistic price (for example Apple at $190). If you add a stock the simulator doesn't know, it gets a random starting price between $50 and $300. Prices reset every time the app restarts.

## How Massive works

Every 15 seconds, the app asks Massive for the prices of all tracked stocks in a single request, then writes them onto the board.

**Important:** the free Massive plan does not include live prices. With a free key, no prices will show up. Beginners should leave the key empty and use the simulator.

## Getting prices to the browser

The browser opens one long-running connection to `/api/stream/prices`. Every half second, if anything changed, the server sends the latest prices for all stocks down that connection. This is called **Server-Sent Events (SSE)**. If the connection drops, the browser reconnects by itself after one second.

The browser uses each update to flash prices green (up) or red (down) and to draw the small charts.

## Which stocks are tracked

The app tracks every stock on your watchlist **plus** every stock you own. If you remove a stock from the watchlist but still own shares, it keeps getting prices. Otherwise your portfolio value would break.

## Status

The market data part is built and tested (73 tests). One known bug remains: real Massive prices are read from the wrong field, so they never reach the board. The simulator is not affected.
