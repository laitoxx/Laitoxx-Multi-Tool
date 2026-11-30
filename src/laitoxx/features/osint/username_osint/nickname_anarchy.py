from __future__ import annotations


class AnarchyVariantsMixin:
    def anarchy_formats(
        self,
        first_name: str = "",
        last_name: str = "",
        middle_name: str = "",
    ) -> list[str]:

        if not first_name and not last_name:
            return []

        results = set()
        f = first_name.lower().strip()
        last = last_name.lower().strip()
        m = middle_name.lower().strip()
        fi = f[0] if f else ""
        li = last[0] if last else ""
        mi = m[0] if m else ""


        if f:
            results.add(f)


        if f and last:
            results.add(f + last)


        if f and last:
            results.add(f + "." + last)


        if f and last:
            results.add((f + last)[:8])


        if f and last:
            results.add(f[:4] + last[:4])


        if f and li:
            results.add(f + li)


        if fi and last:
            results.add(fi + "." + last)


        if fi and last:
            results.add(fi + last)


        if last and f:
            results.add(last + f)


        if last and f:
            results.add(last + "." + f)


        if last and fi:
            results.add(last + fi)


        if last:
            results.add(last)


        if last and fi:
            results.add(last + "." + fi)


        if last and f:
            results.add(last + "." + f)


        if fi and last:
            results.add(fi.upper() + last.capitalize())


        if f:
            for d in range(10):
                results.add(f + str(d))


        if fi and li:
            results.add(fi + li)


        if fi and mi and last:
            results.add(fi + mi + last)


        if f and m and last:
            results.add(f + m + last)


        if fi and mi and li:
            results.add(fi + mi + li)


        if fi and li:
            results.add(fi.upper() + li.upper())


        if f and last:
            results.add(f.capitalize() + last.capitalize())


        if f and last:
            results.add(f.capitalize() + "." + last.capitalize())


        if last:
            results.add(last.capitalize())


        if f and last:
            base_fl = f + last

            for d in range(10):
                results.add(base_fl + str(d))

            for dd in [0, 1, 11, 22, 33, 42, 55, 66, 69, 77, 88, 99]:
                results.add(base_fl + f"{dd:02d}")


        if f and last:
            for sep in [".", "-", "_"]:
                results.add(f + sep + last)
                results.add(last + sep + f)
                results.add(fi + sep + last)
                results.add(last + sep + fi)

        return list(results)
