from __future__ import annotations


class NicknameDiscoveryMixin:
    def find_alt_accounts(
        self,
        candidates: list[str],
        threshold: float = 0.55,
    ) -> list[tuple[str, float]]:

        scored = []
        for c in candidates:
            if c.lower() == self.username.lower():
                continue
            sim = self.similarity_score(c)
            if sim >= threshold:
                scored.append((c, sim))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored

    def generate_all(
        self,
        first_name: str = "",
        last_name: str = "",
        middle_name: str = "",
    ) -> list[str]:

        all_variants: set[str] = set()
        all_variants.add(self.username)
        all_variants.add(self.username.lower())


        for gen_method in [
            self.leetspeak_variants,
            self.homoglyph_variants,
            self.prefix_suffix_variants,
            self.separator_variants,
            self.numeric_variants,
            self.transposition_variants,
            self.deletion_variants,
            self.case_variants,
        ]:
            all_variants.update(gen_method())


        if first_name or last_name:
            all_variants.update(self.name_permutations(first_name, last_name, middle_name))


        if not first_name and not last_name:
            pairs = self.decompose_username()
            for f, last in pairs[:5]:
                all_variants.update(self.anarchy_formats(f, last))


        all_variants.discard("")


        original = self.username.lower()
        sorted_variants = sorted(
            all_variants,
            key=lambda v: (v.lower() != original, len(v), v.lower()),
        )

        return sorted_variants[: self.max_variants]
