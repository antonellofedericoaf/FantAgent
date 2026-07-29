class MatchEventParser:

    RECORD_SEPARATOR = "¬~"
    FIELD_SEPARATOR = "¬"
    VALUE_SEPARATOR = "÷"

    def player_substitutions(
        self,
        payload: str,
        player_external_id: str,
    ):
        substituted_in = None
        substituted_out = None

        for record in payload.split(
            self.RECORD_SEPARATOR
        ):
            fields = self._fields(record)
            minute = self._minute(
                self._first_value(fields, "IB")
            )
            event_type = None

            for key, value in fields:
                if key == "IE":
                    event_type = value
                elif (
                    key == "IM"
                    and value == player_external_id
                ):
                    if event_type == "6":
                        substituted_out = minute
                    elif event_type == "7":
                        substituted_in = minute

        return substituted_in, substituted_out

    def enrich_match(
        self,
        match,
        player_external_id: str,
        payload: str,
    ):
        substituted_in, substituted_out = (
            self.player_substitutions(
                payload,
                player_external_id,
            )
        )

        match.substituted_in_minute = substituted_in
        match.substituted_out_minute = substituted_out

        if substituted_in is not None:
            match.starter = False
            match.on_bench = True
        elif substituted_out is not None:
            match.starter = True
            match.on_bench = False
        elif (
            match.played
            and match.minutes is not None
            and match.minutes >= 90
        ):
            match.starter = True
            match.on_bench = False

        return match

    def _fields(self, record):
        fields = []

        for field in record.split(
            self.FIELD_SEPARATOR
        ):
            if self.VALUE_SEPARATOR not in field:
                continue

            key, value = field.split(
                self.VALUE_SEPARATOR,
                1,
            )
            fields.append((key, value))

        return fields

    @staticmethod
    def _first_value(fields, target):
        for key, value in fields:
            if key == target:
                return value
        return None

    @staticmethod
    def _minute(value):
        if not value:
            return None

        normalized = value.strip().rstrip("'")

        try:
            return int(normalized.split("+", 1)[0])
        except ValueError:
            return None
