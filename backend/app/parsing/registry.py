from app.parsing.base import StatementParser
from app.parsing.bilt import BiltParser
from app.parsing.capital_one import CapitalOneParser
from app.parsing.cfna import CfnaParser
from app.parsing.chase import ChaseParser
from app.parsing.citi import CitiParser
from app.parsing.dayforce import DayforceParser
from app.parsing.fidelity import FidelityParser
from app.parsing.kraken import KrakenParser
from app.parsing.marcus import MarcusParser
from app.parsing.navy_federal import NavyFederalParser
from app.parsing.navy_federal_card import NavyFederalCardParser
from app.parsing.netbenefits import NetBenefitsParser
from app.parsing.venmo import VenmoParser
from app.parsing.w2 import W2Parser
from app.parsing.wells_fargo import WellsFargoParser

# New institution: write a parser module and add it here.
PARSERS: list[StatementParser] = [
    NavyFederalParser(),
    MarcusParser(),
    ChaseParser(),
    CapitalOneParser(),
    WellsFargoParser(),
    BiltParser(),
    CitiParser(),
    CfnaParser(),
    NavyFederalCardParser(),
    FidelityParser(),
    KrakenParser(),
    VenmoParser(),
    DayforceParser(),
    NetBenefitsParser(),
    W2Parser(),
]
