#!/usr/bin/env python3
"""
语雀更新记录爬虫 - 自动抓取最新更新数据并生成网页
（触发构建 v5：小游戏折线改绿色#10b981，终点不再用红色）
"""
import re
import json
import os
from datetime import datetime, timedelta, timezone
from urllib.request import Request, urlopen
from urllib.parse import unquote
from collections import Counter

# 中国时区 (UTC+8)
CN_TZ = timezone(timedelta(hours=8))

def now_cn():
    """获取中国时区的当前时间"""
    return datetime.now(CN_TZ)

# ========== 配置 ==========
YUQUE_URL = "https://www.yuque.com/douyamoli/2026/wt13txo97lyeqwk0"
MINIGAME_DOC_URL = "https://www.yuque.com/douyamoli/2026/le9to5tanb17suuq"  # 魔力小游戏维护更新记录
MINIGAME_SPLIT_DATE = "2026-12-03"  # 小游戏日志独立日：主日志自此起不再按关键词标记小游戏
OUTPUT_DIR = "./dist"
# ==========================

def fetch_yuque_page(url=YUQUE_URL):
    """抓取语雀页面HTML，提取appData"""
    try:
        req = Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "zh-CN,zh;q=0.9",
            }
        )
        with urlopen(req, timeout=30) as resp:
            return resp.read().decode("utf-8")
    except Exception as e:
        print(f"[警告] 抓取语雀页面失败({url}): {e}")
        return None

def extract_doc_ids(html):
    """从页面HTML中提取book_id，并从目录中定位主更新记录和小游戏更新记录两份文档"""
    if not html:
        return None, {}
    try:
        m = re.search(r'window\.appData\s*=\s*JSON\.parse\(decodeURIComponent\("(.*?)"\)\)', html)
        if m:
            data = json.loads(unquote(m.group(1)))
            book_id = data.get("book", {}).get("id")
            docs = {}
            for item in data.get("book", {}).get("toc", []):
                title = str(item.get("title", ""))
                doc_id = item.get("doc_id")
                if not doc_id:
                    continue
                if "维护更新记录" in title:
                    if "小游戏" in title:
                        docs["minigame"] = str(doc_id)
                    else:
                        docs["main"] = str(doc_id)
            return str(book_id) if book_id else None, docs
    except Exception as e:
        print(f"[警告] 提取doc信息失败: {e}")
    return None, {}

def fetch_doc_content(book_id, doc_id, referer=YUQUE_URL):
    """通过语雀API获取文档内容"""
    try:
        api_url = f"https://www.yuque.com/api/docs/{doc_id}?book_id={book_id}"
        req = Request(api_url, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": referer
        })
        with urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("data", {}).get("content", "")
    except Exception as e:
        print(f"[警告] API获取文档内容失败(doc_id={doc_id}): {e}")
        return None

def classify_item(text):
    """单条更新内容分类，返回标签列表"""
    tags = []
    # 小游戏关键词：仅对12-03之前的历史主日志记录生效（见 generate_html 中的日期过滤）
    if any(kw in text for kw in ["家园农场", "传奇之旅"]):
        tags.append("小游戏")
    if any(kw in text for kw in ["修复", "修正", "异常", "错误", "失效", "无效", "重叠消失", "无法", "bug", "闪退", "崩溃", "挂端"]):
        tags.append("BUG修复")

    new_signals = [
        "新开放", "新增", "新功能", "新道具", "新称号", "新宠物", "新任务", "新副本", "新伙伴",
        "开放", "上架", "新上架",
        "添加新", "添加道具", "添加物品", "添加装备",
        "增加道具", "增加物品", "增加装备", "增加称号", "增加宠物", "增加NPC", "增加地图", "增加任务", "增加副本", "增加商城", "增加商店", "增加售卖", "增加商品", "增加皮肤", "增加坐骑", "增加礼包", "增加家园",
    ]

    if "功能开放" in text:
        pass
    elif "增加" in text and "详情" in text:
        pass
    elif any(kw in text for kw in new_signals):
        tags.append("新内容")
    elif "增加" in text or "添加" in text:
        opt_words = ["几率", "概率", "掉率", "积分", "上限", "数量", "限制", "经验", "产出", "掉落率", "消耗", "等待", "时间", "次数", "费用", "耐久", "标识", "选项", "窗口", "可存放", "价格", "费用", "上限", "下限"]
        pattern = r'(?:增加|添加).{0,5}(?:' + '|'.join(opt_words) + r')|(?:' + '|'.join(opt_words) + r').{0,5}(?:增加|添加)'
        if re.search(pattern, text):
            pass
        elif "添加至" not in text:
            tags.append("新内容")

    if any(kw in text for kw in ["降低", "提高", "更改为", "调整", "修改", "取消", "缩短", "降低至", "提高至", "大幅度", "减少", "增加几率", "增加概率", "增加掉率", "增加积分", "增加上限", "增加数量", "增加限制", "增加经验", "增加产出", "增加掉落率", "增加产出几率", "增加消耗", "增加等待", "增加时间", "增加次数", "增加费用", "增加耐久", "增加详情", "增加标识", "增加选项", "增加窗口", "更改为", "调整", "修改", "取消", "降低", "提高", "缩短", "更改为", "降低至", "提高至", "大幅度", "增加可存放"]):
        tags.append("优化")

    if not tags:
        tags.append("优化")
    return tags

def classify_date(items, is_season=False, is_minigame=False):
    """日期级别分类，返回标签字符串"""
    if is_season:
        return "新赛季"
    if is_minigame:
        return "小游戏"

    all_tags = []
    for item in items:
        all_tags.extend(classify_item(item))

    counts = Counter(all_tags)
    total = len(items)

    significant = []
    if counts.get("小游戏", 0) >= 1:
        significant.append("小游戏")
    if counts.get("BUG修复", 0) >= 1:
        significant.append("BUG修复")
    if counts.get("新内容", 0) >= 3 or counts.get("新内容", 0) / total >= 0.30:
        significant.append("新内容")
    if counts.get("优化", 0) >= 2 or counts.get("优化", 0) / total >= 0.20 or not significant:
        significant.append("优化")

    priority = {"小游戏": 0, "BUG修复": 1, "新内容": 2, "优化": 3}
    sorted_tags = sorted(significant, key=lambda x: priority.get(x, 99))
    return "/".join(sorted_tags[:2])

def extract_dates_from_lake(content):
    """从Lake格式HTML中提取日期和更新内容 - 修复版：按日期标题位置切片"""
    if not content:
        return None

    updates = []
    try:
        # 修复：只匹配红色日期标题（#DF2A3F），避免条目内的蓝色<strong>被误截断
        # 同时匹配特殊赛季标题：如 "2026-09 赛季版本内容更新"
        positions = []
        for m in re.finditer(r'<strong>[^<]*<span[^>]*color:\s*#DF2A3F[^>]*>(\d{4}-\d{2}(?:-\d{2})?)\s*(?:赛季版本内容更新)?</span>[^<]*</strong>', content):
            raw_title = m.group(1)
            is_season = "赛季" in m.group(0)
            # 赛季标题映射为固定日期 2026-09-12
            date_str = "2026-09-12" if is_season else raw_title
            positions.append((m.start(), date_str, is_season))

        for i in range(len(positions)):
            start_pos = positions[i][0]
            end_pos = positions[i+1][0] if i+1 < len(positions) else len(content)
            section = content[start_pos:end_pos]

            date_str = positions[i][1]
            is_season = positions[i][2]
            items = re.findall(r'\d+、([^<]+)', section)
            items = [i.strip() for i in items if i.strip()]
            items = [i.replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">") for i in items]
            if items:
                record = {"date": date_str, "items": items}
                if is_season:
                    record["is_season"] = True
                updates.append(record)

        # 去重：同一天可能出现多次（如赛季标题 + 正式日期）
        seen = set()
        unique_updates = []
        for u in updates:
            key = u["date"]
            if key not in seen:
                seen.add(key)
                unique_updates.append(u)

        unique_updates.sort(key=lambda x: x["date"])
        print(f"[调试] Lake格式提取到 {len(unique_updates)} 条记录")
        return unique_updates
    except Exception as e:
        print(f"[警告] Lake格式解析失败: {e}")
        return None

def extract_minigame_dates(content):
    """从小游戏Lake文档提取更新记录。
    格式：<游戏名> <YYYY-MM-DD> 标题行，之后是 `1内容` `2内容` 连续编号段落"""
    if not content:
        return None

    updates = []
    try:
        # 定位含日期的标题段落
        positions = []
        for m in re.finditer(r'<p[^>]*>(?:<span[^>]*>)?([^<]*?\d{4}-\d{2}-\d{2}[^<]*?)(?:</span>)?</p>', content):
            title_txt = m.group(1).strip()
            dm = re.search(r'(\d{4}-\d{2}-\d{2})', title_txt)
            if not dm:
                continue
            date_str = dm.group(1)
            game = title_txt[:dm.start()].strip() or "小游戏"
            positions.append((m.start(), date_str, game))

        for i in range(len(positions)):
            start_pos = positions[i][0]
            end_pos = positions[i+1][0] if i+1 < len(positions) else len(content)
            section = content[start_pos:end_pos]
            date_str = positions[i][1]
            game = positions[i][2]

            items = []
            for pm in re.finditer(r'<p[^>]*>(.*?)</p>', section):
                ptxt = re.sub(r'<[^>]+>', '', pm.group(1)).strip()
                im = re.match(r'^(\d+)[、.．]?\s*(.+)$', ptxt)
                if im:
                    txt = im.group(2).strip()
                    txt = txt.replace("&quot;", '"').replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
                    if txt:
                        items.append(txt)
            if items:
                updates.append({"date": date_str, "items": items, "is_minigame": True, "game": game})

        print(f"[调试] 小游戏日志提取到 {len(updates)} 条记录")
        return updates
    except Exception as e:
        print(f"[警告] 小游戏日志解析失败: {e}")
        return None

def merge_updates(*update_lists):
    """合并多个来源的更新记录：同日期合并条目，保留标记"""
    combined = {}
    for lst in update_lists:
        if not lst:
            continue
        for u in lst:
            d = u["date"]
            if d in combined:
                combined[d]["items"].extend(u["items"])
                combined[d]["is_season"] = combined[d].get("is_season") or u.get("is_season", False)
                combined[d]["is_minigame"] = combined[d].get("is_minigame") or u.get("is_minigame", False)
                if u.get("is_minigame"):
                    combined[d]["minigame_item_count"] = combined[d].get("minigame_item_count", 0) + len(u["items"])
                if u.get("game") and "game" not in combined[d]:
                    combined[d]["game"] = u["game"]
            else:
                rec = {"date": d, "items": list(u["items"])}
                if u.get("is_season"):
                    rec["is_season"] = True
                if u.get("is_minigame"):
                    rec["is_minigame"] = True
                    rec["minigame_item_count"] = len(u["items"])
                if u.get("game"):
                    rec["game"] = u["game"]
                combined[d] = rec
    return [combined[d] for d in sorted(combined.keys())]

def extract_dates_from_html(html):
    """从纯文本HTML中提取日期和更新内容（备用方法）"""
    if not html:
        return None
    updates = []
    date_pattern = r'(\d{4}-\d{2}-\d{2})\s*\n((?:\d+[、．.]\s*[^\n]+\n?)+)'
    matches = re.findall(date_pattern, html)
    for date_str, content in matches:
        items = re.findall(r'\d+[、．.]\s*([^\n]+)', content)
        updates.append({"date": date_str, "items": [item.strip() for item in items if item.strip()]})
    updates.sort(key=lambda x: x["date"])
    return updates

def get_fallback_data():
    """获取本地兜底数据（最后一次已知的完整记录）"""
    main = [
        {"date": "2026-05-09", "items": ["封印商店上架封印卡100张道具", "修复传承坐骑道具说明错误", "传承佣兵技能耗魔降低50%", "宠物市场传送员增加传送点", "特殊仓库增加可存放物品", "家园宠物鉴定费用降低为8万魔币"]},
        {"date": "2026-05-10", "items": ["修复山贼盗贼破坏狂无法封印", "技能守护领域设置为守护神得意技", "家园宠物采集制作工费降低为30", "宠物家园增加家园仓库功能", "取消家园宠物背包金币", "修复小石像怪宠物蛋问题"]},
        {"date": "2026-05-11", "items": ["钓鱼产出几率增加", "特殊仓库取消采集材料放入", "所有佣兵宠物属性更新", "特殊仓库调整位置至最下方", "家园工作部署页面增加详情", "家园宠物放生页面增加技能详情", "精品商店增加售卖高级助手", "家园仓库取出物品功能开放"]},
        {"date": "2026-05-13", "items": ["打开宠物蛋时自动刷新忠诚度", "修复宝藏猎人技能寻觅问题", "灵魂封印卡更改为单局可封印多个", "家园宠物鉴定出现10级技能概率增加"]},
        {"date": "2026-05-15", "items": ["家园宠物鉴定10级技能概率增加", "获取家园卡增加兑换功能", "黑白钥匙起司任务取消职业限制", "失落的文明系列任务取消职业限制", "宠物回收皮肤增加", "宠物丢地消失时间更改为24小时", "特殊仓库增加可存放物品"]},
        {"date": "2026-05-19", "items": ["任务狮鹫兽捕捉修改", "神兽传送掉落率提高", "树精神兽双王增加佣兵之证掉落", "每日任务找寻物品调整", "特殊仓库增加可存储物品", "流星山丘黄金树精任务取消职业限制", "任务凤凰的羽毛修改"]},
        {"date": "2026-05-22", "items": ["狩猎采集增加螃蟹选项", "佣兵巫师和咒术修正技能显示", "部分任务采集统一修改为1级挖掘", "任务索奇亚古文明调查修改", "特殊仓库增加可存放任务物品", "修复守护领域4技能异常", "道具豆芽宝石开放使用", "法兰城竞技场连战增加首饰掉落"]},
        {"date": "2026-05-27", "items": ["修复佣兵奥义复活之光可选中死亡玩家", "特殊仓库增加可存放道具", "每日任务取消寻找装备", "在线答题增加周三晚上八点开启"]},
        {"date": "2026-06-04", "items": ["宠物寄售管理页面调整", "宠物摆摊续期价格降低", "修复野外任务采集点无效", "添加道具聚魔100可存放特殊仓库", "狮鹫捕捉任务孵化时间降低"]},
        {"date": "2026-06-07", "items": ["宠物皮卡丘更改为固定血攻档位", "增加地狱看门犬和迷你龙Lv1级点位", "人物宠物佣兵物理输出技能增加20%伤害", "黑白钥匙起司任务等待时间降低", "修复法兰竞技场地狱连战问题", "任务七宗罪修改", "家园宠物寿命归0不再直接删除", "家园宠物制作委托可设置数量", "砸蛋显示时间缩短", "砸蛋增加奖品", "娱乐大厅增加NPC银行职员"]},
        {"date": "2026-06-14", "items": ["再生花园香草药剂使用时间降低", "特殊仓库允许在娱乐大厅内使用", "娱乐大厅增加NPC万能收购", "道具砂糖800袋取消确认选项", "特殊仓库允许存放道具", "追月得意技修改为剑士职业", "任务半山3阿鲁卡那斯的蛋孵化时间降低", "世界BOSS神兽传说合成系统重制"]},
        {"date": "2026-06-17", "items": ["开启端午节活动", "杂货商店上架道具磁石定位仪", "无尽神器增加查看已献祭道具列表功能"]},
        {"date": "2026-06-23", "items": ["修复茱萸木采集无效", "人物宠物佣兵物理输出技能伤害提高至30%", "功能NPC道具管理增加回收砸蛋称号", "竞技场10连新增4把武器掉落", "神兽武器新增弓杖回力小刀", "关闭端午礼包限购NPC"]},
        {"date": "2026-06-27", "items": ["奥义技能支持守护神职业学习", "增加奥义技能必须要转生才可以学习", "树精长老神兽双王传送凭证掉率增加5%", "取消阿尔戈斯任务2贝亚掉落魔族之角", "法兰竞技场10连和砸蛋活动增加低概率获取魔族之角", "进阶区域任务勇闯恶魔城获得宠物蛋几率调整", "武器神兽小刀增加精神属性"]},
        {"date": "2026-07-02", "items": ["修复战神铠甲物品栏中重叠消失的问题", "修复宠物暗黑僧侣无法捕捉的问题", "魔珠系列任务调整取消两个步骤的物品需求", "裂空挑战合成NPC移动到法兰城裂空守护者旁边位置", "进阶区域豆芽商店中的道具职业存储绑价格由188降低为88豆芽币", "宝石装饰系统增加2次确认窗口防止误触", "道具荣誉勋章耐久提高至100点", "兰国8道具豪华的头巾缓慢的小刀超级内裤耐久提高至10点", "兰国4道具祈祷的围巾取消兑换次数限制", "进阶区域豆芽商店中增加道具特殊仓库扩展绑"]},
        {"date": "2026-07-10", "items": ["秘藏地图禁止放宠物", "新增功能自动加点和加点模拟器在人物明细页面中点击加点设置", "击败神兽后的巫师静谧之间更改为不限制职业进入", "道具寄售摆摊上限由20格增加至30格下次更新增加为40格", "道具摆摊创建续费费用由500G增加至1WG道具寄售费用由10G增加至1000G", "进阶区域3转时找人物转生NPC对话即可获得道具青铜令牌", "巅峰竞技场重制从进阶区域找NPC对话进入需求道具青铜令牌", "巅峰竞技场可以使用特殊仓库掉落的材料可以存放特殊仓库掉落的材料均不可交易", "巅峰竞技场增加NPC装备进阶", "道具祝福宝石增加装备耐久时当前耐久同步增加", "更改宝石石榴石对首饰进行装饰时增加的耐久详细数值自行在NPC处鉴定查看"]},
        {"date": "2026-07-15", "items": ["打包箱子的叠加数量由10改为1000", "道具市场上架道具价格更改为单价可以按数量购买复数商品请重新定价上架", "道具市场魔币储蓄上限由10万更改为100万", "道具寄售上架费用由1000G降低为500G", "转生证明2/3/4/5掉落几率由10%增加至35%道具更改为不可交易丢地消失", "谜之迷宫固定刷新至坐标682.150", "特殊仓库添加部分物品", "亚留特村任务海贼的洞穴修复采集部分问题", "巅峰竞技场削弱强度"]},
        {"date": "2026-07-17", "items": ["修复巅峰竞技场蛮荒王者战挂端的问题", "削弱巅峰竞技场强度", "提高奥义技能掉落几率", "巅峰竞技场地图中不掉装备耐久"]},
        {"date": "2026-07-26", "items": ["每日签到聚魔香可以在NPC道具管理合成叠加道具", "道具无尽塔钥匙和道场挑战书取消限时", "道具无尽塔钥匙和道场挑战书更改为可叠加", "每日签到增加随机典藏卡奖励", "童话王国伊利村寻找失踪的作家任务更改为可以重复完成"]},
        {"date": "2026-08-01", "items": ["宠物家园取消寿命限制", "竞技场连战逆袭的牛鬼取消掉落鬼吻鲑的BOSS", "佣兵管理NPC增加佣兵宠物重置点数功能", "宠物家园宠物鉴定费用由8W降低为2W", "童话王国沉睡村沉睡村的杀人事件侦探帽更改为固定属性已做完该任务的玩家可以找管理员重新重置该任务", "挑战黄金十二宫预热将会在下次更新正式开放具体玩法内容已在网站公布", "原道具青铜令牌更改图档更改名称为巅峰令牌", "巅峰竞技场BOSS继续削弱10%属性"]},
        {"date": "2026-08-11", "items": ["道具雅典娜权杖更改为可叠加上限100", "开放黄金十二宫挑战", "大幅度降低无尽挑战需要的费用取消挑战+1选项增加挑战层数+500选项", "新手料理更改为10级料理", "功能变身消耗积分由35降低至5冷却时间由6小时增加至12小时", "任务童话王国阿里巴巴四十大盗中大盗之歌道具增加ABC标识方便更快通过任务", "法兰城竞技场地狱连战增加道具雅典娜权杖掉落", "法兰城竞技场噩梦连战雅典娜权杖掉落几率增加", "功能赛季限购增加弓手佣兵礼包格斗佣兵礼包", "魔币称号加成效果提高详见网站称号加成介绍", "增加称号雅典娜的守护者详见网站称号加成介绍", "极系列称号添加至巅峰竞技场各级别王者挑战掉落详见网站称号加成介绍", "新手宠物更改为黄蜂形象种族调整为昆虫系其他不变", "佣兵品阶从A品阶开始每品阶增加5%减伤最高品阶时减伤40%"]},
        {"date": "2026-09-01", "items": ["修复称号忘川渡魂者", "巅峰竞技场大部分BOSS取消双动", "比卡丘宠物蛋签到由每月25天获得修改为10天获得"]},
        {"date": "2026-09-12", "items": ["装备魔攻突破500加成重新设计", "传承武道统御者生命成长和攻击成长增加", "传承元素操控者生命成长和魔攻成长增加", "取消守护神职业", "宠物洗档卷由260次洗档满档保底降低至150次洗档即可满档保底", "恢复等级锁玩法初始60级每天自动解锁2级上限", "取消赛季限购传承佣兵直接上架至道具商城", "增加每日限购和每周限购礼包NPC赛季限购更名为道具限购", "新手福袋65级和85级各增加特殊仓库扩展卷*1", "世界BOSS神兽碎片不再分区四神兽碎片道具统一为神兽之魂碎片", "新手福袋85级取消减伤药剂增加随机佣兵箱*5豆芽币*100", "迷宫灵堂深绿2转迷宫迷宫宝箱数量增加详见网站游戏指南", "家园宠物更名为家园助手部分说明细节更改宠物不再直接鉴定为家园宠物变更为兑换为助手形象不再单一"], "is_season": True},
        {"date": "2026-09-14", "items": ["修复随机典藏卡在背包已满的情况下仍然可以使用的问题", "修复皮卡丘宠物蛋签到由每月25天获得修改为10天获得", "渡劫修仙战斗后随机获取的灵气值修改为每提升一个小境界获取值翻倍", "道具灵气丹100更名为灵气丹下品", "传承佣兵增加EXBUFF详情见网站", "渡劫修仙与敌方怪物平均等级差5级获得灵气值修改至等级差10级也可以获取灵气值详情见网站介绍已更新"]},
    ]
    minigame = [
        {"date": "2026-12-03", "items": ["当前佩戴的称号移到自己的战斗角色卡正上方", "线路切换默认收起，点击右上角的当前线路即可展开", "修复改造属性中的 全技能+1词条,无效问题。", "所有的技能书籍增加可以选择数量分解。", "修复道士召唤的宝宝没有攻击动作的问题", "城镇中增加账号银行", "取消战力榜等已知问题"], "is_minigame": True, "game": "传奇之旅"},
    ]
    return merge_updates(main, minigame)

def generate_html(updates):
    """生成最终的 HTML 文件
    - 折线图分两条线：主游戏更新一条线、小游戏更新一条线（时间轴为真实日期）
    - 两条线终点均为"今天"：显示各自距上次更新已等待的天数
    - 主页计时/统计仅基于主游戏更新
    """
    today = now_cn()
    today_str = today.strftime("%Y-%m-%d")

    # 拆分主游戏与小游戏序列（同日合并的记录可同时属于两个序列）
    main_records = []   # 含主日志条目的记录
    mg_records = []     # 含小游戏条目的记录
    for u in updates:
        mg_count = u.get("minigame_item_count", 0)
        if mg_count < len(u["items"]):
            main_records.append(u)
        if mg_count > 0:
            mg_records.append(u)

    def _ts(date_str):
        """日期 -> 毫秒时间戳（中国时区零点）"""
        return int(datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=CN_TZ).timestamp() * 1000)

    # 主游戏折线点（x=日期， y=距上一次主游戏更新的间隔）
    main_pts = []
    main_pt_colors = []
    main_pt_sizes = []
    main_interval = {}   # date -> 距上一次主游戏更新的天数
    for i in range(1, len(main_records)):
        d1 = datetime.strptime(main_records[i-1]["date"], "%Y-%m-%d")
        d2 = datetime.strptime(main_records[i]["date"], "%Y-%m-%d")
        days = (d2 - d1).days
        main_interval[main_records[i]["date"]] = days
        main_pts.append({"x": _ts(main_records[i]["date"]), "y": days})
        main_pt_colors.append("#f59e0b" if main_records[i].get("is_season") else "#667eea")
        main_pt_sizes.append(6)
    # 主游戏折线终点：今天（等待中）
    today_ts = int(today.timestamp() * 1000)
    days_since_main = (today - datetime.strptime(main_records[-1]["date"], "%Y-%m-%d").replace(tzinfo=CN_TZ)).days
    main_pts.append({"x": today_ts, "y": days_since_main})
    main_pt_colors.append("#e74c3c")
    main_pt_sizes.append(8)

    # 小游戏折线点（仅小游戏自己的更新间隔，终点为"今天"显示已等待天数）
    mg_pts = []
    mg_pt_colors = []
    mg_pt_sizes = []
    mg_interval = {}     # date -> 距上一次小游戏更新的天数
    for i in range(1, len(mg_records)):
        d1 = datetime.strptime(mg_records[i-1]["date"], "%Y-%m-%d")
        d2 = datetime.strptime(mg_records[i]["date"], "%Y-%m-%d")
        days = (d2 - d1).days
        mg_interval[mg_records[i]["date"]] = days
        mg_pts.append({"x": _ts(mg_records[i]["date"]), "y": days})
        mg_pt_colors.append("#10b981")
        mg_pt_sizes.append(6)
    # 小游戏折线终点：今天（等待中）—— 保持绿色，不用红色
    if mg_records:
        days_since_mg = (today - datetime.strptime(mg_records[-1]["date"], "%Y-%m-%d").replace(tzinfo=CN_TZ)).days
        mg_pts.append({"x": today_ts, "y": days_since_mg})
        mg_pt_colors.append("#10b981")
        mg_pt_sizes.append(8)

    # 读取 Git commit hash
    git_sha = os.environ.get("GITHUB_SHA", "")
    version = f"{git_sha[:7]}" if git_sha else "local"

    # 统计（仅主游戏）
    main_intervals_only = [p["y"] for p in main_pts[:-1]]
    avg_interval = round(sum(main_intervals_only) / len(main_intervals_only), 1) if main_intervals_only else 0
    min_interval = min(main_intervals_only) if main_intervals_only else 0
    max_interval = max(main_intervals_only) if main_intervals_only else 0

    # 生成分类标签颜色映射
    tag_colors = {
        "小游戏": "#8b5cf6",
        "BUG修复": "#c53030",
        "新内容": "#059669",
        "优化": "#2563eb",
        "新赛季": "#d97706"
    }

    # 生成明细列表HTML - 倒序排列，带分类标签
    list_html = ""

    list_html += f'''
        <div class="update-item now-item">
            <span class="update-date"><span id="todayListDate"></span>（今天）</span>
            <span class="update-content summary">等待下次更新...</span>
            <span class="update-interval"><span class="waiting" id="daysSinceWaiting"></span></span>
        </div>'''

    for i in range(len(updates) - 1, -1, -1):
        u = updates[i]
        is_season = u.get("is_season", False)
        is_minigame = u.get("is_minigame", False)
        mg_count = u.get("minigame_item_count", 0)
        has_main_part = mg_count < len(u["items"])

        # 间隔：主日志部分按主游戏序列计，纯小游戏记录按小游戏序列计
        if has_main_part:
            iv = main_interval.get(u["date"])
            interval_str = '<span style="color:#999;">首次</span>' if iv is None else f'<span class="days">{iv} 天</span>'
        else:
            iv = mg_interval.get(u["date"])
            interval_str = '<span style="color:#999;">首次</span>' if iv is None else f'<span class="days" style="color:#8b5cf6;">{iv} 天</span>'

        if is_season:
            summary = "S2赛季开启 版本内容更新"
            if len(u["items"]) > 1:
                summary += f" 等{len(u['items'])}条"
        elif is_minigame:
            game = u.get("game", "小游戏")
            first = u["items"][0][:18] + "..." if len(u["items"][0]) > 18 else u["items"][0]
            summary = f"{game} · {first}"
            if len(u["items"]) > 1:
                summary += f" 等{len(u['items'])}条"
        else:
            summary = u["items"][0][:20] + "..." if len(u["items"][0]) > 20 else u["items"][0]
            if len(u["items"]) > 1:
                summary += f" 等{len(u['items'])}条"

        # 生成分类标签HTML
        tag_str = classify_date(u["items"], is_season, is_minigame)
        # 12-03起：主日志（原地址）内容不再标记小游戏，标签仅来自小游戏更新日志
        if not is_minigame and u["date"] >= MINIGAME_SPLIT_DATE and "小游戏" in tag_str:
            tag_str = "/".join(t for t in tag_str.split("/") if t != "小游戏") or "优化"
        tag_html = ""
        for t in tag_str.split("/"):
            color = tag_colors.get(t, "#666")
            tag_html += f'<span class="update-tag" style="background:{color}15;color:{color};">{t}</span>'

        # 赛季/小游戏记录特殊样式
        if is_season:
            item_class = "update-item season-item"
        elif is_minigame:
            item_class = "update-item minigame-item"
        else:
            item_class = "update-item"

        list_html += f'''
            <div class="{item_class}" data-idx="{i}">
                <span class="update-date">{u["date"]}
                    <span class="update-tags">{tag_html}</span>
                </span>
                <span class="update-content summary">{summary}</span>
                <span class="update-interval">{interval_str}</span>
            </div>'''

    updates_json = json.dumps(updates, ensure_ascii=False)
    main_pts_json = json.dumps(main_pts)
    mg_pts_json = json.dumps(mg_pts)
    main_pt_colors_json = json.dumps(main_pt_colors)
    main_pt_sizes_json = json.dumps(main_pt_sizes)
    mg_pt_colors_json = json.dumps(mg_pt_colors)
    mg_pt_sizes_json = json.dumps(mg_pt_sizes)
    x_min = _ts(updates[0]["date"])
    last_main_date_json = json.dumps(main_records[-1]["date"])

    html = f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>豆芽魔力 更新间隔统计</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.7/dist/chart.umd.min.js"></script>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
            background: #f5f7fa;
            color: #333;
            min-height: 100vh;
        }}
        .container {{
            max-width: 1200px;
            margin: 0 auto;
            padding: 30px 20px;
        }}
        .header {{
            text-align: center;
            margin-bottom: 30px;
        }}
        .header h1 {{
            font-size: 28px;
            color: #2c3e50;
            margin-bottom: 8px;
        }}
        .header .subtitle {{
            font-size: 14px;
            color: #7f8c8d;
        }}
        .current-date {{
            text-align: center;
            font-size: 16px;
            color: #555;
            margin-bottom: 20px;
            padding: 12px;
            background: #fff;
            border-radius: 10px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.06);
        }}
        .current-date .date-label {{ color: #999; font-size: 13px; }}
        .current-date .date-value {{ font-weight: 600; color: #2c3e50; }}
        .stats-bar {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
            gap: 15px;
            margin-bottom: 25px;
        }}
        .stat-card {{
            background: #fff;
            border-radius: 12px;
            padding: 20px;
            text-align: center;
            box-shadow: 0 2px 12px rgba(0,0,0,0.06);
            transition: transform 0.2s;
        }}
        .stat-card:hover {{ transform: translateY(-2px); }}
        .stat-card.highlight {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: #fff;
        }}
        .stat-card.highlight .stat-label {{ color: rgba(255,255,255,0.8); }}
        .stat-card.highlight .stat-value {{ color: #fff; }}
        .stat-card.mg {{ border-top: 3px solid #8b5cf6; }}
        .stat-label {{ font-size: 13px; color: #999; margin-bottom: 6px; }}
        .stat-value {{ font-size: 28px; font-weight: 700; color: #2c3e50; }}
        .chart-container {{
            background: #fff;
            border-radius: 12px;
            padding: 25px;
            box-shadow: 0 2px 12px rgba(0,0,0,0.06);
            margin-bottom: 20px;
        }}
        .chart-title {{
            font-size: 16px;
            font-weight: 600;
            color: #2c3e50;
            margin-bottom: 15px;
            padding-bottom: 10px;
            border-bottom: 1px solid #eee;
        }}
        .chart-wrapper {{ position: relative; height: 400px; }}
        .update-list {{
            background: #fff;
            border-radius: 12px;
            padding: 25px;
            box-shadow: 0 2px 12px rgba(0,0,0,0.06);
        }}
        .update-list h3 {{
            font-size: 16px;
            font-weight: 600;
            color: #2c3e50;
            margin-bottom: 15px;
            padding-bottom: 10px;
            border-bottom: 1px solid #eee;
        }}
        .update-item {{
            display: grid;
            grid-template-columns: 110px 1fr 55px;
            align-items: center;
            padding: 7px 10px;
            border-bottom: 1px solid #f0f0f0;
            font-size: 14px;
            line-height: 1.4;
            gap: 8px;
            cursor: pointer;
            transition: background 0.15s;
        }}
        .update-item:hover {{ background: #f8f9ff; }}
        .update-item:last-child {{ border-bottom: none; }}
        .update-item.now-item {{
            background: #fff8f8;
            border-radius: 8px;
            margin-bottom: 4px;
            border-bottom: 2px solid #ffe0e0;
            cursor: default;
        }}
        .update-item.now-item:hover {{ background: #fff8f8; }}
        .update-item.season-item {{
            background: linear-gradient(90deg, #fffbeb 0%, #fff 100%);
            border-left: 3px solid #f59e0b;
            border-bottom: 1px solid #fde68a;
        }}
        .update-item.season-item:hover {{ background: linear-gradient(90deg, #fef3c7 0%, #fff 100%); }}
        .update-item.minigame-item {{
            background: linear-gradient(90deg, #f5f3ff 0%, #fff 100%);
            border-left: 3px solid #8b5cf6;
            border-bottom: 1px solid #ddd6fe;
        }}
        .update-item.minigame-item:hover {{ background: linear-gradient(90deg, #ede9fe 0%, #fff 100%); }}
        .update-date {{ font-weight: 600; color: #2c3e50; font-size: 13px; display: flex; flex-direction: column; gap: 2px; }}
        .update-tags {{ display: flex; flex-wrap: wrap; gap: 3px; }}
        .update-tag {{
            font-size: 10px;
            padding: 1px 4px;
            border-radius: 3px;
            font-weight: 500;
            line-height: 1.2;
            white-space: nowrap;
        }}
        .update-content.summary {{
            color: #888;
            font-size: 12px;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }}
        .update-interval {{
            color: #666;
            font-size: 13px;
            text-align: right;
            font-variant-numeric: tabular-nums;
        }}
        .update-interval .days {{ font-weight: 600; color: #667eea; }}
        .update-interval .waiting {{
            font-weight: 600;
            color: #e74c3c;
            animation: pulse 1.5s infinite;
        }}
        @keyframes pulse {{
            0%, 100% {{ opacity: 1; }}
            50% {{ opacity: 0.6; }}
        }}
        .sync-info {{
            text-align: center;
            margin: 15px 0;
            font-size: 12px;
            color: #999;
            padding: 8px;
            background: #fff;
            border-radius: 8px;
            box-shadow: 0 1px 4px rgba(0,0,0,0.04);
        }}
        .sync-info .last-sync {{ color: #667eea; font-weight: 500; }}
        .footer {{
            text-align: center;
            margin-top: 30px;
            font-size: 12px;
            color: #aaa;
        }}
        .version {{
            display: inline-block;
            font-family: "SFMono-Regular", Consolas, "Liberation Mono", Menlo, monospace;
            font-size: 11px;
            color: #888;
            background: #f0f0f0;
            padding: 2px 8px;
            border-radius: 10px;
            margin-left: 6px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>豆芽魔力 更新间隔统计</h1>
            <p class="subtitle">统计每次维护更新之间的间隔天数（折线已按主游戏 / 小游戏分开）</p>
        </div>

        <div class="sync-info">
            <span>数据自动同步于 </span>
            <span class="last-sync">{today_str} {today.strftime("%H:%M")}</span>
            <span> · 每4小时自动抓取语雀最新数据</span>
        </div>

        <div class="current-date">
            <span class="date-label">今天是 </span>
            <span class="date-value" id="todayDisplay"></span>
        </div>

        <div class="stats-bar">
            <div class="stat-card">
                <div class="stat-label">主游戏更新次数</div>
                <div class="stat-value">{len(main_records)}</div>
            </div>
            <div class="stat-card mg">
                <div class="stat-label">小游戏更新次数</div>
                <div class="stat-value" style="color:#8b5cf6;">{len(mg_records)}</div>
            </div>
            <div class="stat-card">
                <div class="stat-label">平均间隔</div>
                <div class="stat-value">{avg_interval} 天</div>
            </div>
            <div class="stat-card">
                <div class="stat-label">最短间隔</div>
                <div class="stat-value">{min_interval} 天</div>
            </div>
            <div class="stat-card">
                <div class="stat-label">最长间隔</div>
                <div class="stat-value">{max_interval} 天</div>
            </div>
            <div class="stat-card highlight">
                <div class="stat-label">距上次主游戏更新已</div>
                <div class="stat-value" id="daysSinceUpdate">--</div>
            </div>
        </div>

        <div class="chart-container">
            <div class="chart-title">更新间隔天数折线图</div>
            <div class="chart-wrapper">
                <canvas id="intervalChart"></canvas>
            </div>
        </div>

        <div class="update-list">
            <h3>更新记录明细（主游戏 {len(main_records)} 次 · 小游戏 {len(mg_records)} 次，点击日期查看详情）</h3>
            <div id="updateList">{list_html}</div>
        </div>

        <div class="footer">
            数据来源：语雀 · 豆芽魔力赛季服攻略 · 维护更新记录（含小游戏） · 自动同步
            <span class="version">{version}</span>
        </div>
    </div>

    <script>
        const updates = {updates_json};
        const mainData = {main_pts_json};
        const mgData = {mg_pts_json};
        const mainPointColors = {main_pt_colors_json};
        const mainPointSizes = {main_pt_sizes_json};
        const mgPointColors = {mg_pt_colors_json};
        const mgPointSizes = {mg_pt_sizes_json};
        const todayTs = mainData[mainData.length - 1].x;
        const CN_OFFSET = 8 * 60 * 60 * 1000;

        function getCNDate(date) {{
            const utc = date.getTime() + date.getTimezoneOffset() * 60 * 1000;
            return new Date(utc + CN_OFFSET);
        }}

        // 计时仅基于主游戏最后一次更新
        const lastUpdateDate = getCNDate(new Date({last_main_date_json} + "T00:00:00+08:00"));

        function getDaysDiff(date1, date2) {{
            const d1 = new Date(date1.getFullYear(), date1.getMonth(), date1.getDate());
            const d2 = new Date(date2.getFullYear(), date2.getMonth(), date2.getDate());
            return Math.floor((d2 - d1) / (1000 * 60 * 60 * 24));
        }}

        function formatDate(date) {{
            const y = date.getFullYear();
            const m = String(date.getMonth() + 1).padStart(2, "0");
            const d = String(date.getDate()).padStart(2, "0");
            const weekDays = ["日", "一", "二", "三", "四", "五", "六"];
            return `${{y}}年${{m}}月${{d}}日 星期${{weekDays[date.getDay()]}}`;
        }}

        function updateToday() {{
            const now = getCNDate(new Date());
            document.getElementById("todayDisplay").textContent = formatDate(now);
            const daysSince = getDaysDiff(lastUpdateDate, now);
            document.getElementById("daysSinceUpdate").textContent = daysSince + " 天";
            const listDate = document.getElementById("todayListDate");
            if (listDate) {{
                const m = String(now.getMonth() + 1).padStart(2, "0");
                const d = String(now.getDate()).padStart(2, "0");
                listDate.textContent = `${{now.getFullYear()}}-${{m}}-${{d}}`;
            }}
            const waiting = document.getElementById("daysSinceWaiting");
            if (waiting) waiting.textContent = daysSince + " 天";
        }}

        updateToday();
        setInterval(updateToday, 60000);

        document.querySelectorAll('.update-item[data-idx]').forEach(item => {{
            const idx = parseInt(item.dataset.idx);
            const data = updates[idx];
            if (!data || !data.items || data.items.length === 0) return;

            const detailDiv = document.createElement("div");
            detailDiv.className = "detail-content";
            detailDiv.style.cssText = "display:none; margin-top:6px; padding:8px 12px; background:#f8f9fa; border-radius:6px; font-size:13px; color:#666; line-height:1.6; grid-column:1/-1;";
            const ol = document.createElement("ol");
            ol.style.cssText = "margin:0; padding-left:18px;";
            const mgTotal = data.minigame_item_count || (data.is_minigame ? data.items.length : 0);
            const mgStart = data.items.length - mgTotal;
            data.items.forEach((content, i) => {{
                const li = document.createElement("li");
                li.style.cssText = "margin:2px 0;";
                li.textContent = content;
                // 小游戏角标：仅小游戏更新日志来源的条目，或12-03前主日志中含关键词的历史条目
                if (i >= mgStart || (data.date < "2026-12-03" && (content.includes("家园农场") || content.includes("传奇之旅")))) {{
                    const badge = document.createElement("span");
                    badge.textContent = "小游戏";
                    badge.style.cssText = "display:inline-block; font-size:10px; padding:0 5px; margin-left:6px; border-radius:3px; background:#8b5cf615; color:#8b5cf6; font-weight:600; vertical-align:middle;";
                    li.appendChild(badge);
                }}
                ol.appendChild(li);
            }});
            detailDiv.appendChild(ol);
            item.appendChild(detailDiv);

            const contentSpan = item.querySelector(".update-content");
            contentSpan.innerHTML += ' <span class="arrow" style="color:#667eea;font-size:10px;">▼</span>';

            item.addEventListener("click", function() {{
                detailDiv.style.display = detailDiv.style.display === "none" ? "block" : "none";
                const arrow = item.querySelector(".update-content .arrow");
                arrow.textContent = detailDiv.style.display === "none" ? "▼" : "▲";
            }});
        }});

        const ctx = document.getElementById("intervalChart").getContext("2d");
        const gradient = ctx.createLinearGradient(0, 0, 0, 400);
        gradient.addColorStop(0, "rgba(102, 126, 234, 0.2)");
        gradient.addColorStop(1, "rgba(102, 126, 234, 0.02)");

        function tsToLabel(ts) {{
            const d = getCNDate(new Date(ts));
            const m = String(d.getMonth() + 1).padStart(2, "0");
            const day = String(d.getDate()).padStart(2, "0");
            return `${{m}}-${{day}}`;
        }}

        new Chart(ctx, {{
            type: "line",
            data: {{
                datasets: [
                    {{
                        label: "主游戏更新",
                        data: mainData,
                        borderColor: "#667eea",
                        backgroundColor: gradient,
                        fill: true,
                        tension: 0.3,
                        pointBackgroundColor: mainPointColors,
                        pointBorderColor: mainPointColors,
                        pointRadius: mainPointSizes,
                        pointHoverRadius: 10,
                        borderWidth: 2.5
                    }},
                    {{
                        label: "小游戏更新",
                        data: mgData,
                        borderColor: "#10b981",
                        backgroundColor: "rgba(16, 185, 129, 0.08)",
                        fill: true,
                        tension: 0.3,
                        pointBackgroundColor: mgPointColors,
                        pointBorderColor: mgPointColors,
                        pointRadius: mgPointSizes,
                        pointHoverRadius: 10,
                        borderWidth: 2.5
                    }}
                ]
            }},
            options: {{
                responsive: true,
                maintainAspectRatio: false,
                plugins: {{
                    legend: {{
                        display: true,
                        position: "top",
                        labels: {{ usePointStyle: true, font: {{ size: 12 }} }}
                    }},
                    tooltip: {{
                        backgroundColor: "rgba(0,0,0,0.8)",
                        titleFont: {{ size: 13 }},
                        bodyFont: {{ size: 14, weight: "bold" }},
                        padding: 12,
                        cornerRadius: 8,
                        callbacks: {{
                            title: function(items) {{
                                return tsToLabel(items[0].parsed.x);
                            }},
                            label: function(context) {{
                                if (context.datasetIndex === 1) {{
                                    if (context.parsed.x === todayTs) {{
                                        return "小游戏已等待 " + context.parsed.y + " 天（未更新）";
                                    }}
                                    return "小游戏间隔 " + context.parsed.y + " 天";
                                }}
                                if (context.parsed.x === todayTs) {{
                                    return "已等待 " + context.parsed.y + " 天（未更新）";
                                }}
                                return "间隔 " + context.parsed.y + " 天";
                            }}
                        }}
                    }}
                }},
                scales: {{
                    y: {{
                        beginAtZero: true,
                        title: {{
                            display: true,
                            text: "间隔天数",
                            font: {{ size: 13, weight: "bold" }}
                        }},
                        grid: {{ color: "rgba(0,0,0,0.05)" }}
                    }},
                    x: {{
                        type: "linear",
                        min: {x_min},
                        max: todayTs,
                        grid: {{ display: false }},
                        ticks: {{
                            font: {{ size: 11 }},
                            maxTicksLimit: 14,
                            callback: function(value) {{
                                return tsToLabel(value);
                            }}
                        }}
                    }}
                }},
                animation: {{
                    duration: 1000,
                    easing: "easeOutQuart"
                }}
            }},
            plugins: [{{
                afterDatasetsDraw: function(chart) {{
                    const c = chart.ctx;
                    chart.data.datasets.forEach((dataset, i) => {{
                        const meta = chart.getDatasetMeta(i);
                        meta.data.forEach((point, index) => {{
                            const raw = dataset.data[index];
                            if (!raw || raw.y === null || raw.y === undefined) return;
                            const isLast = raw.x === todayTs;
                            c.save();
                            c.font = isLast ? "bold 13px sans-serif" : "bold 12px sans-serif";
                            c.fillStyle = i === 1 ? "#10b981" : (isLast ? "#e74c3c" : "#555");
                            c.textAlign = "center";
                            c.textBaseline = "bottom";
                            c.fillText(raw.y + "天", point.x, point.y - 12);
                            c.restore();
                        }});
                    }});
                }}
            }}]
        }});
    </script>
</body>
</html>'''

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(os.path.join(OUTPUT_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)

    print(f"[成功] 已生成 {OUTPUT_DIR}/index.html")
    print(f"  - 主游戏 {len(main_records)} 条，小游戏 {len(mg_records)} 条")
    print(f"  - 平均间隔: {avg_interval} 天（主游戏）")
    print(f"  - 距上次主游戏更新已 {days_since_main} 天")
    if mg_records:
        print(f"  - 距上次小游戏更新已 {days_since_mg} 天")

def main():
    print(f"[{now_cn().strftime('%Y-%m-%d %H:%M:%S')}] 开始抓取语雀数据...")
    print(f"目标: {YUQUE_URL}")
    print(f"小游戏: {MINIGAME_DOC_URL}")

    main_updates = None
    minigame_updates = None

    # 抓取主页面HTML（两个文档同属一个知识库，目录里能拿到两个doc_id）
    html = fetch_yuque_page()
    if html:
        book_id, docs = extract_doc_ids(html)
        if book_id:
            print(f"[调试] book_id={book_id}, docs={docs}")
            if docs.get("main"):
                content = fetch_doc_content(book_id, docs["main"], referer=YUQUE_URL)
                if content:
                    main_updates = extract_dates_from_lake(content)
            if docs.get("minigame"):
                content = fetch_doc_content(book_id, docs["minigame"], referer=MINIGAME_DOC_URL)
                if content:
                    minigame_updates = extract_minigame_dates(content)
        else:
            print("[警告] 无法从页面提取book_id")

    if not main_updates and html:
        print("[方法2] 尝试从HTML直接提取...")
        main_updates = extract_dates_from_html(html)

    updates = merge_updates(main_updates, minigame_updates)

    if not updates:
        print("[警告] 所有抓取方法均失败，使用本地兜底数据")
        updates = get_fallback_data()
    else:
        print(f"[成功] 抓取到 {len(updates)} 条更新记录（主日志 {len(main_updates) if main_updates else 0} 条，小游戏 {len(minigame_updates) if minigame_updates else 0} 条）")

    generate_html(updates)
    print("[完成] 处理完毕！")

if __name__ == "__main__":
    main()
