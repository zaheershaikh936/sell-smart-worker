from datetime import date

from app.common.tracing import traced
from app.integrations.llm.client import LlmClient, LlmError
from app.modules.offers.dto import (
    FestivalOffers,
    Offer,
    Offers,
    OfferType,
    SuggestOffersRequest,
)
from app.modules.offers.prompts import system_prompt

ATTEMPTS = 2


class OffersService:
    def __init__(self, llm: LlmClient) -> None:
        self._llm = llm

    @traced("worker.offers")
    async def suggest(self, request: SuggestOffersRequest) -> Offers:
        system = system_prompt(date.today(), request.min_offers_per_festival)
        user = request.model_dump_json(by_alias=True)
        # One more try if the model breaks a rule that the schema cannot express.
        for _ in range(ATTEMPTS):
            answer = await self._llm.extract(system=system, user=user, schema=Offers)
            if (offers := _checked(answer, request)) is not None:
                return offers
        raise LlmError("The LLM did not return enough usable offers")


def _checked(answer: Offers, request: SuggestOffersRequest) -> Offers | None:
    """Keeps only offers that follow the rules. None if a festival has too few."""
    types = {item.id: item for item in request.offer_types}
    found = {item.name: item.offers for item in answer.festivals}
    festivals = []
    for festival in request.festivals:
        offers = _usable(found.get(festival.name, []), types)
        if len(offers) < request.min_offers_per_festival:
            return None
        festivals.append(FestivalOffers(name=festival.name, offers=_one_best(offers)))
    return Offers(festivals=festivals)


def _usable(offers: list[Offer], types: dict[str, OfferType]) -> list[Offer]:
    kept: dict[str, Offer] = {}
    for offer in offers:
        kind = types.get(offer.offer_type)
        if kind is None or offer.offer_type in kept:
            continue
        percent = None
        if kind.discount:
            if offer.discount_percent is None:
                continue
            # Pulled into the range the platform allows.
            percent = min(max(offer.discount_percent, kind.discount.min), kind.discount.max)
        kept[offer.offer_type] = offer.model_copy(update={"discount_percent": percent})
    return list(kept.values())


def _one_best(offers: list[Offer]) -> list[Offer]:
    best = next((i for i, offer in enumerate(offers) if offer.is_best), 0)
    return [offer.model_copy(update={"is_best": i == best}) for i, offer in enumerate(offers)]
