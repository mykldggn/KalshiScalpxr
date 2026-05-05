from __future__ import annotations


class CrossVenueArbPlanner:
    def __init__(self) -> None:
        self.watchlist = [
            {
                "canonicalMarket": "NBA Lakers moneyline",
                "primaryTicker": "NBA-LAL-GSW-WIN",
                "secondaryTicker": "pending_secondary_mapping",
                "status": "unmapped",
            },
            {
                "canonicalMarket": "MLB Yankees moneyline",
                "primaryTicker": "MLB-NYY-BOS-WIN",
                "secondaryTicker": "pending_secondary_mapping",
                "status": "unmapped",
            },
            {
                "canonicalMarket": "EPL Arsenal moneyline",
                "primaryTicker": "EPL-ARS-MCI-WIN",
                "secondaryTicker": "pending_secondary_mapping",
                "status": "unmapped",
            },
        ]

    def snapshot(self) -> dict:
        return {
            "enabled": False,
            "status": "Kalshi-first scaffold",
            "executionMode": "single_venue_only",
            "trackedPairs": len(self.watchlist),
            "readyPairs": 0,
            "opportunities": [],
            "notes": [
                "Cross-exchange arbitrage is not part of the MVP execution path.",
                "The planner exists now so future venue adapters can publish normalized markets into the same comparison layer.",
                "When a second venue is live, this module should score spread, fees, fill risk, and hedge slippage before routing.",
            ],
            "watchlist": self.watchlist,
        }
