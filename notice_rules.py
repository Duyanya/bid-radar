"""采集、历史回填和网页共用的公告分组。原始栏目保留在数据库中。"""
import re


DIRECT = re.compile(r"直接采购|单一来源|单一采购|直采(?:公示|公告|项目|结果)")
DIRECT_BODY = re.compile(
    r"(?:进行|采用|采取|转为|转|拟以|实施)(?:了)?(?:直接采购|单一来源)|"
    r"(?:直接采购|单一来源)(?:的?供应商|论证情况|采购供应商|原因|采购公示)")
CANDIDATE = re.compile(r"候选(?:人|单位|供应商|厂商|公示)|评审推荐")
RESULT = re.compile(
    r"(?:采购|招标|评审|评标|询比|比选|遴选|谈判|资格预审|竞价|询价|评选|入围|招募|定标|中标|中选|成交)结果"
    r"|结果(?:公告|公示|公布|通知)|(?:中标|中选|成交|入围|定标|流标|废标)(?:人|单位|供应商)?(?:公告|公示|通知书|$)"
    r"|(?:采购|招标|询比|比选)失败(?:公告|公示)|(?:终止|终结)(?:公告|公示)")


def notice_info(row):
    """以标题的具体阶段优先于站点粗分类。需求公示须有直采依据。"""
    title = re.sub(r"\s+", "", row.get("title") or "")
    source = re.sub(r"\s+", "", row.get("source_notice_type") or row.get("notice_type") or "")
    direct = bool(DIRECT.search(title + " " + source) or
                  row.get("publish_type") in ("ow7t", "ONE_SOURCE_PROCUREMENT"))
    if not direct and any(k in title + source for k in ("需求公示", "采购公示", "事前公示")):
        direct = bool(DIRECT_BODY.search(re.sub(r"\s+", "", row.get("content") or "")))
    candidate = bool(CANDIDATE.search(title))
    result = bool(RESULT.search(title))
    if not (candidate or result) and not direct:
        candidate = bool(CANDIDATE.search(source) or row.get("publish_type") == "CANDIDATE_PUBLICITY")
        result = bool(RESULT.search(source) or source in ("结果", "中标人", "中选人", "成交人")
                      or row.get("publish_type") in ("SELECTION_RESULTS", "n0eves", "023001", "023002"))
    group = "result" if direct or result or candidate else "tender"
    role = ""
    label = source
    if group == "result":
        if candidate:
            role = "候选人"
            kind = re.search(r"(?:中选|中标|成交|入围)候选人", title + " " + source)
            label = (kind.group() if kind else "候选人") + "公示"
        elif result:
            role = "结果公示"
            kind = re.search(r"(?:采购|招标|评审|评标|询比|比选|中标|中选|成交|入围)结果", title)
            stop = re.search(r"(?:流标|废标|终止|终结|失败)(?:公告|公示)", title)
            label = stop.group() if stop else (kind.group() if kind else "采购结果") + "公示"
            if "评审结果" in title or "评标结果" in title:
                role = "评审公示"
        else:
            role = "拟采购供应商"
            label = "需求公示" if "需求公示" in title else "公示"
        if direct:
            label = ("单一来源" if "单一来源" in title and "直接采购" not in title else "直接采购") + label
    else:
        kind = re.search(r"(招标|询比采购|询比|比选|谈判采购|谈判|询价|资格预审|变更)公告", title)
        if kind:
            label = kind.group()
    return dict(notice_group=group, is_direct=direct, supplier_role=role,
                notice_type=label, source_notice_type=source)


def annotate(row):
    row.update(notice_info(row))
    return row


def is_result(row):
    return notice_info(row)["notice_group"] == "result"


# 只接收明确的供应商栏或具名邀请，不从采购人、代理、资格要求中猜测。
SUPPLIER_LABEL = re.compile(
    r"(?:拟定的?|拟邀请的?|拟采购的?|拟选择的?|拟选定的?|拟成交的?|拟合作的?)?"
    r"(?:直接采购|单一来源采购|单一来源|采购)?(?:供应商|供货商|供应单位|供应厂家|厂商|厂家|合作单位|采购对象)"
    r"(?:的?名称|的?全称|名单)?(?:为|是|如下)?[：:]"
    r"|(?:直接采购|单一来源采购|单一来源)(?:供应商|厂商|对象)(?:的?名称)?(?=\n)"
    r"|(?:拟向|拟邀请|拟与)(?=[^\n，。；]{2,70}(?:公司|研究院|研究所|大学)(?:进行|实施|直接|采购|开展|签订|谈判))")
PACKAGE = r"(?:(?:标包|标段|采购包|包件|包|份额)\s*[一二三四五六七八九十\dA-Z]+[：:、.．]|[（(]?\d+[）).．、])"
COMPANY = re.compile(
    r"[\u4e00-\u9fffA-Za-z0-9（）()·&－—\-]{2,65}?"
    r"(?:(?:股份有限公司|有限责任公司|有限公司|公司)(?:[\u4e00-\u9fff]{0,12}分公司)?"
    r"|(?:研究院|研究所|设计院|大学|学院|事务所|集团|中心|厂)(?=[\n，。；、,;]|$))")


def direct_suppliers(text):
    # 移动 PDF 的栏目标题和公司间常用多个不换行空格，电信则直接分行。
    text = re.sub(r"(供应商名称|供应商的名称|厂商名称|厂家名称)[\s\xa0]+(?![：:])", r"\1：", text or "")
    flat = re.sub(r"[ \t\u3000\xa0\r]+", "", text or "")
    names = []
    for m in SUPPLIER_LABEL.finditer(flat):
        if re.search(r"(?:原|非|潜在|其他|推荐|代理机构|招标代理|采购人)$", flat[:m.start()]):
            continue
        tail = flat[m.end():].lstrip("\n")
        # 兼容 PDF 公司名折行。包号、采购人及下一节标题仍是边界。
        tail = re.sub(r"(?<=[\u4e00-\u9fff（）()])\n(?!采购人|招标人|代理|采购包|标包|包\d)(?=[\u4e00-\u9fff（）()])", "", tail[:1800])
        for _ in range(50):
            tail = re.sub(r"^[\n，,、；;]*(?:" + PACKAGE + r")?[\n【\[]*", "", tail)
            if re.match(r"采购人|招标人|采购代理|招标代理|代理机构|详见|待定|资格|应为|满足|具有|不适用|联系人", tail):
                break
            name = COMPANY.match(tail)
            if not name or re.search(r"代理机构|采购人|应为|资格要求|依法|须为|不得", name.group()):
                break
            if name.group() not in names:
                names.append(name.group())
            tail = tail[name.end():]
            if not re.match(r"[\n，,、；;]|" + PACKAGE, tail):
                break
    return "、".join(names) or None
