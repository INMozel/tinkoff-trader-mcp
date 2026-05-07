"""Liquid Russian stock universe (MOEX) with FIGI mapping."""

# Top-30 most liquid РФ stocks (cross-sector). Maintained list — update via
# `python -m tinkoff_trader_mcp.universe --refresh` (uses Tinkoff API).
UNIVERSE: dict[str, str] = {
    # Banks / Finance
    "SBER":  "BBG004730N88",
    "SBERP": "BBG0047315Y7",
    "VTBR":  "BBG004730ZJ9",
    "TCSG":  "BBG00QPYJ5H0",
    "MOEX":  "BBG004730JJ5",
    # Oil & Gas
    "GAZP":  "BBG004730RP0",
    "ROSN":  "BBG004731354",
    "LKOH":  "BBG004731032",
    "TATN":  "BBG004RVFFC0",
    "TATNP": "BBG004S68829",
    "NVTK":  "BBG00475KKY8",
    "SNGS":  "BBG0047315D0",
    "SNGSP": "BBG004S681M2",
    # Metals & Mining
    "GMKN":  "BBG004731489",
    "PLZL":  "BBG000R607Y3",
    "CHMF":  "BBG00475K6C3",
    "NLMK":  "BBG004S681B4",
    "MAGN":  "BBG004S68507",
    "RUAL":  "BBG008F2T3T2",
    "ALRS":  "BBG004S68B31",
    # Power
    "HYDR":  "BBG00475K2X9",
    "IRAO":  "BBG004S68473",
    # Telecom
    "MTSS":  "BBG004S681W1",
    # Retail
    "MGNT":  "BBG004RVFCY3",
    "X5":    "BBG00JXH12C8",
    # Chemicals / Agro
    "PHOR":  "BBG004S689R0",
    # Transport
    "AFLT":  "BBG004S683W7",
    # Tech
    "YDEX":  "BBG006L8G4H1",
}


SECTOR_MAP: dict[str, str] = {
    "SBER": "finance", "SBERP": "finance", "VTBR": "finance", "TCSG": "finance", "MOEX": "finance",
    "GAZP": "oilgas", "ROSN": "oilgas", "LKOH": "oilgas", "TATN": "oilgas", "TATNP": "oilgas",
    "NVTK": "oilgas", "SNGS": "oilgas", "SNGSP": "oilgas",
    "GMKN": "metals", "PLZL": "metals", "CHMF": "metals", "NLMK": "metals", "MAGN": "metals",
    "RUAL": "metals", "ALRS": "metals",
    "HYDR": "power", "IRAO": "power",
    "MTSS": "telecom",
    "MGNT": "retail", "X5": "retail",
    "PHOR": "chemicals",
    "AFLT": "transport",
    "YDEX": "tech",
}


def get_figi(ticker: str) -> str | None:
    return UNIVERSE.get(ticker.upper())


def get_sector(ticker: str) -> str:
    return SECTOR_MAP.get(ticker.upper(), "other")
