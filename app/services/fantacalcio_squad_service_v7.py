from app.services.fantacalcio_squad_service_v6 import (
    FantacalcioStrategicSquadService as StrategicV6,
)


class FantacalcioStrategicSquadService(StrategicV6):
    MODEL_VERSION = "fantacalcio_squad_v3.4"

    @classmethod
    def _slot_frontier(cls, players, required, starter_required, budget):
        slot_caps = cls._slot_price_caps(required, starter_required)
        # Il pool è già ordinato per qualità decrescente: il conteggio di
        # selezione coincide quindi con lo slot gerarchico nel reparto.
        states = {(0, 0, 0): (0.0, [])}
        for player in players:
            updated = dict(states)
            for (count, starters, cost), (score, selected) in states.items():
                next_count = count + 1
                next_cost = cost + player["classic_current"]
                if count >= required or next_cost > budget:
                    continue
                cap = slot_caps.get(next_count)
                if cap is not None and player["classic_current"] > cap:
                    continue

                reserve_key = (next_count, starters, next_cost)
                reserve_player = {**player, "squad_slot": "reserve"}
                reserve_value = score + player["quality_score"] * 0.32
                if (
                    reserve_key not in updated
                    or reserve_value > updated[reserve_key][0]
                ):
                    updated[reserve_key] = (
                        reserve_value, selected + [reserve_player]
                    )

                if starters < starter_required:
                    starter_key = (next_count, starters + 1, next_cost)
                    starter_player = {**player, "squad_slot": "starter"}
                    starter_value = score + player["quality_score"]
                    if (
                        starter_key not in updated
                        or starter_value > updated[starter_key][0]
                    ):
                        updated[starter_key] = (
                            starter_value, selected + [starter_player]
                        )
            states = updated
        return {
            cost: value
            for (count, starters, cost), value in states.items()
            if count == required and starters == starter_required
        }

    @staticmethod
    def _slot_price_caps(required, starter_required):
        if required == 8 and starter_required == 3:  # Difensori
            return {6: 4, 7: 3, 8: 1}
        if required == 8 and starter_required == 4:  # Centrocampisti
            return {7: 3, 8: 1}
        if required == 6 and starter_required == 3:  # Attaccanti
            return {6: 6}
        return {}
