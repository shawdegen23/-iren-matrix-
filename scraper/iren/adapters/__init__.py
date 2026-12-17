from .base import DocRef, Http
from .legistar import Legistar
from .rivcocob import RivCoCOB
from .granicus import Granicus
from .civicweb import CivicWeb
from .static_pages import StaticPages
from .simbli import Simbli
from .meeting_portals import PrimeGov, CivicClerk, EScribe

ADAPTERS = {a.name: a for a in [Legistar, RivCoCOB, Granicus, CivicWeb, StaticPages, Simbli, PrimeGov, CivicClerk, EScribe]}
