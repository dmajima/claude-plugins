# 指摘の集約（報告書の「指摘」= 親と「該当箇所」= 子）
# - 台帳の指摘は ID ごと（観点・場所ごと）に 1 件ある。報告書では、同じ内容の指摘を 1 つの親にまとめ、場所を子として並べる
#   （台帳と ID は変えない。再確認〔retest〕は今までどおり ID で行う）
# - 子（該当箇所）: 同じ場所の指摘は 1 か所にまとめる。同じ場所とは、同じファイルで
#   ・同じ観点なら、行の範囲が重なる（規則の違いで同じ処理を 2 回拾ったもの）
#   ・違う観点なら、引用の行か検出の行の範囲が同じ（同じ処理を別の観点でも指摘したもの）
#   ・依存なら、同じパッケージの同じ版（勧告ごとの指摘を 1 か所に）
# - 親（指摘）: 自社のコードと設定は観点ごと、依存はパッケージごと（原因は使っている版で、直し方〔更新・置き換え〕が同じため）
# - 1 か所が複数の観点に当たるときは、いちばん多くの箇所に当たる観点の親に 1 回だけ入れる（同数なら重大度の高い指摘の観点、
#   それも同じなら並び順の先の観点）。ほかの観点は、その箇所と親に「あわせて指摘した観点」として残し、その観点の親がほかにあれば
#   相互に示す（どの指摘も黙って消さない。ID の数は、まとめる前と後で同じ）
# - 並び順と番号: 親は、中の直していない指摘（未対応・修正確認待ち）をまとめた重さ（weight。重大度 → 悪性の報告 → KEV → EPSS）。直した指摘だけの親は
#   後ろに置く。子は、直していない箇所が先で、その中は重大度 → 悪性の報告 → KEV → パス → 行。番号は report_render が、
#   推定だけの親を後ろに分けてから付ける（KEV に載った物か、悪性と報告された部品がある親は分けない。指摘 1、該当箇所 1-1）。番号はその報告書の中だけのもの
# - ここは読むだけの純粋な関数（ファイルにもネットワークにも触れない。文も作らない）
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from ledger import severity

KIND_VIEWPOINT = "viewpoint"
KIND_PACKAGE = "package"
ACTIVE_STATES = ("open", "fix_pending")  # 直していない（未対応・修正確認待ち）


def is_active(view):
    return view["state"] in ACTIVE_STATES


def package_of(view):
    """依存の指摘のパッケージ（無ければ None）"""
    location = view["finding"]["location"]
    package = location.get("package")
    return package if location.get("kind") == "package" and isinstance(package, dict) else None


def key_of(view):
    """親の鍵: 依存は (package, エコシステム, 名前)、ほかは (viewpoint, 観点の ID)"""
    package = package_of(view)
    if package is not None:
        return (KIND_PACKAGE, str(package.get("ecosystem")).lower(), str(package.get("name")).lower())
    return (KIND_VIEWPOINT, view["finding"]["class"]["viewpoint_id"])


def _ranges(view):
    """(引用の行の範囲, 検出の行の範囲) のうち、行のあるもの"""
    finding = view["finding"]
    out = []
    for location in (finding["location"], (finding.get("detection") or {}).get("location") or {}):
        start, end = location.get("line_start"), location.get("line_end")
        if isinstance(start, int) and start > 0:
            out.append((start, end if isinstance(end, int) and end >= start else start))
    return out


def same_place(a, b):
    """2 つの指摘が同じ場所（同じ処理）か"""
    la, lb = a["finding"]["location"], b["finding"]["location"]
    if la.get("path") != lb.get("path"):
        return False
    pa, pb = package_of(a), package_of(b)
    if pa is not None or pb is not None:
        return pa is not None and pb is not None and key_of(a) == key_of(b) and pa.get("version") == pb.get("version")
    if la.get("config_key") and lb.get("config_key") and la["config_key"] != lb["config_key"]:
        return False
    ra, rb = _ranges(a), _ranges(b)
    if key_of(a) == key_of(b):
        return any(x[0] <= y[1] and y[0] <= x[1] for x in ra for y in rb)
    return any(x == y for x in ra for y in rb)


class Spot(object):
    """該当箇所 1 か所。views は同じ場所の指摘（親の観点の指摘が先、その中は並び順）。number は「1-2」の形（番号を付けるまで None）。
    active は直していない指摘があるか、order は並び順（直していない指摘があれば、その中のいちばん先）"""

    __slots__ = ("views", "group", "number", "active", "order")

    def __init__(self, items):
        """items は [(並び順の番号, 指摘), …]（番号の順）"""
        self.views = [view for _order, view in items]
        self.group = None
        self.number = None
        self.active = any(is_active(view) for view in self.views)
        self.order = min(order for order, view in items if is_active(view) or not self.active)

    def unresolved(self):
        """直していない指摘（無ければ全部）"""
        return [view for view in self.views if is_active(view) or not self.active]

    @property
    def view(self):
        """代表の指摘（所在の表示に使う）"""
        return self.views[0]

    def keys(self):
        """この場所に当たる親の鍵（並び順。重複なし）"""
        out = []
        for view in self.views:
            key = key_of(view)
            if key not in out:
                out.append(key)
        return out

    def also(self):
        """親の鍵のほかに当たる鍵（あわせて指摘した観点）"""
        return [key for key in self.keys() if key != self.group.key]


class Group(object):
    """指摘（親）。spots は該当箇所。linked は、ほかの親に入った、この鍵にも当たる該当箇所"""

    __slots__ = ("key", "spots", "linked", "number")

    def __init__(self, key):
        self.key = key
        self.spots = []
        self.linked = []
        self.number = None

    @property
    def kind(self):
        return self.key[0]

    @property
    def views(self):
        return [view for spot in self.spots for view in spot.views]

    def own_views(self):
        """親の鍵に当たる指摘だけ"""
        return [view for view in self.views if key_of(view) == self.key]

    def also(self):
        """あわせて指摘した鍵と、その箇所の数 [(鍵, 数)]（箇所の順）"""
        counts = {}
        for spot in self.spots:
            for key in spot.also():
                counts[key] = counts.get(key, 0) + 1
        return list(counts.items())

    def order(self):
        """並び順の鍵（直していない箇所のある親が先。重さは、直していない指摘から決める）"""
        live = [spot for spot in self.spots if spot.active] or self.spots
        return (not live[0].active,) + weight([view for spot in live for view in spot.unresolved()]) + (min(spot.order for spot in live),)


def weight(views):
    """指摘のまとまりの重さ（小さいほど先に並べる）: 重大度のいちばん高いもの → 悪性と報告された部品があるか → KEV に載ったものがあるか → EPSS のいちばん
    高い値。まとまりで決めるので、KEV 掲載と示した親は、同じ重大度の中で、示していない親より先になる（悪性と報告された部品を除く）"""
    scores = [score for score in (severity.epss_score(view["finding"]) for view in views) if score is not None]
    return (-max(severity.order_rank(view["level"]) for view in views),) + _marks(views) + (-max(scores) if scores else 1,)


def _marks(views):
    """同じ重大度の中で先に並べる印（悪性と報告された部品があるか・KEV に載ったものがあるか。小さいほど先）"""
    found = [view["finding"] for view in views]
    return (not any(severity.malicious(finding) for finding in found), not any(severity.kev_listed(finding) for finding in found))


def spots_of(views):
    """指摘（並び順）を該当箇所にまとめる"""
    by_path = {}  # 総当たりで比べる組。依存は 1 つの依存の記録に多く集まるので、同じパッケージの同じ版ごとに先に分ける
    for index, view in enumerate(views):
        package = package_of(view)
        exact = (key_of(view), str(package.get("version"))) if package is not None else None
        by_path.setdefault((view["finding"]["location"].get("path"), exact), []).append((index, view))
    out = []
    for items in by_path.values():
        clusters = []
        for index, view in items:
            touching = [cluster for cluster in clusters if any(same_place(view, other) for _order, other in cluster)]
            merged = [item for cluster in touching for item in cluster] + [(index, view)]
            clusters = [cluster for cluster in clusters if cluster not in touching] + [merged]
        for cluster in clusters:
            out.append(Spot(sorted(cluster, key=lambda item: item[0])))
    out.sort(key=lambda spot: spot.order)
    return out


def _primary(spot, counts):
    """この場所を入れる親の鍵"""

    def rank(key):
        views = [view for view in spot.views if key_of(view) == key]
        return (counts[key], max(severity.order_rank(view["level"]) for view in views))

    best = None
    for key in spot.keys():
        if best is None or rank(key) > rank(best):
            best = key
    return best


def _spot_sort_key(spot):
    location = spot.view["finding"]["location"]
    ranges = _ranges(spot.view)
    heavy = -max(severity.order_rank(view["level"]) for view in spot.unresolved())
    return (not spot.active, heavy) + _marks(spot.unresolved()) + (str(location.get("path")), ranges[0][0] if ranges else 0, spot.order)


def build(views):
    """指摘の見方（report_render の _view。並び順）→ 親（Group）の並び。番号は付けない"""
    spots = spots_of(views)
    counts = {}
    for spot in spots:
        for key in spot.keys():
            counts[key] = counts.get(key, 0) + 1
    groups = {}
    for spot in spots:
        key = _primary(spot, counts)
        group = groups.get(key)
        if group is None:
            group = groups[key] = Group(key)
        spot.group = group
        # 親の観点の指摘を先に置く（所在と引用の代表にする）
        spot.views.sort(key=lambda view: key_of(view) != key)
        group.spots.append(spot)
    for spot in spots:
        for key in spot.also():
            if key in groups:
                groups[key].linked.append(spot)
    for group in groups.values():
        group.spots.sort(key=_spot_sort_key)
    return sorted(groups.values(), key=lambda group: group.order())


def assign_numbers(groups):
    """親に 1 からの番号、該当箇所に「親の番号-箇所の番号」を付ける"""
    for number, group in enumerate(groups, 1):
        group.number = number
        for index, spot in enumerate(group.spots, 1):
            spot.number = "%d-%d" % (number, index)
    return groups
