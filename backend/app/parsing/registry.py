from app.parsing.base import StatementParser
from app.parsing.capital_one import CapitalOneParser
from app.parsing.chase import ChaseParser
from app.parsing.marcus import MarcusParser
from app.parsing.navy_federal import NavyFederalParser

# New institution: write a parser module and add it here.
PARSERS: list[StatementParser] = [
    NavyFederalParser(),
    MarcusParser(),
    ChaseParser(),
    CapitalOneParser(),
]
