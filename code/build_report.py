"""Regenerate the main figures used in the LaTeX paper."""
import pandas as pd
from common import ROOT
from figures import draw
from area_residuals import area_residuals

if __name__ == '__main__':
    draw(pd.read_csv(ROOT/'data/processed/listings.csv'),
         pd.read_csv(ROOT/'report/tables/test_predictions.csv'))
    area_residuals()
