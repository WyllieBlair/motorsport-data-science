"""How many laps a full safety car lasts, to check the four laps the simulator assumes."""

from pathlib import Path

import pandas as pd

from racelab.cautions import KINDS, deployments
from racelab.openf1 import get

YEARS = range(2023, 2027)
OUT = Path(__file__).parent / "results" / "safety-car-length.csv"


def lengths(messages: pd.DataFrame) -> list[int]:
    """Laps each full safety car was out, counting the lap of its call and the lap it came in.

    Any that ended another way, such as a red flag or the flag at the finish, are left out.
    """
    text = messages["message"].astype(str).str.upper()
    came_in = messages.loc[text.str.contains("SAFETY CAR IN THIS LAP"), "lap_number"].dropna()
    found = deployments(messages)
    calls = found.loc[found["Kind"] == KINDS[0], "Lap"].tolist()
    return [int(came_in[came_in.between(lap, following)].min()) - lap + 1
            for lap, following in zip(calls, calls[1:] + [999])
            if came_in.between(lap, following).any()]


def main() -> None:
    rows = []
    for year in YEARS:
        sessions = get("sessions", year=year, session_name="Race")
        for race in sessions[~sessions["is_cancelled"].astype(bool)].itertuples():
            rows += [{"Year": year, "Circuit": race.circuit_short_name, "Laps": laps}
                     for laps in lengths(get("race_control", session_key=race.session_key))]
    table = pd.DataFrame(rows)
    table.to_csv(OUT, index=False)
    print(len(table), "safety cars:", table["Laps"].describe().round(2).to_dict())


if __name__ == "__main__":
    main()
