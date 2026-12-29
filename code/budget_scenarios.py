"""Reproduce the paper's affordability table from all listings, including query-only rows."""
import csv

from common import ROOT


def scenarios(rows):
    for limit in (1800, 2000, 2200, 2500):
        for extra in (0, 200):
            for rooms in (1, 2):
                rents = [int(row['rent']) for row in rows if int(row['rooms']) == rooms]
                ceiling = (limit - extra) * rooms
                eligible = sum(rent <= ceiling for rent in rents)
                yield {
                    'monthly_budget': limit,
                    'extra_per_person': extra,
                    'rooms': rooms,
                    'whole_rent_limit': ceiling,
                    'listings': len(rents),
                    'affordable': eligible,
                    'at_limit': rents.count(ceiling),
                    'affordable_pct': round(100 * eligible / len(rents), 2),
                }


def main():
    with (ROOT / 'data/processed/listings.csv').open(encoding='utf-8-sig', newline='') as source:
        results = list(scenarios(list(csv.DictReader(source))))
    output = ROOT / 'report/tables/budget_scenarios.csv'
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('w', encoding='utf-8-sig', newline='') as dest:
        writer = csv.DictWriter(dest, fieldnames=results[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(results)


if __name__ == '__main__':
    main()
