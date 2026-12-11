"""演示数据 seed 脚本（可重复执行，幂等）。

创建：演示机构、5 类角色账号、3 名 synthetic 老人（LOW/MEDIUM/HIGH 场景）、
家属联系人与绑定、体征历史、默认风险规则版本、3 份中文演示文档。

所有老人数据均为合成演示数据（synthetic/demo），不含真实患者信息。
"""
from __future__ import annotations

import asyncio
import hashlib
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import async_db_session, get_engine
from app.models import (
    Document,
    Elder,
    ElderFamilyBinding,
    FamilyContact,
    Organization,
    OutboxJob,
    RiskRuleVersion,
    User,
    VitalSign,
)
from app.services.default_rules import DEFAULT_RULES_DICT

SYNTHETIC_NOTICE = "SYNTHETIC/DEMO 数据：本记录为软件演示合成的虚构信息，非真实患者数据。"

DEMO_ACCOUNTS = [
    ("org_admin", "机构管理员", "ORG_ADMIN", "Admin@123456"),
    ("caregiver", "护理人员", "CAREGIVER", "Care@123456"),
    ("family", "家属用户", "FAMILY", "Family@123456"),
    ("auditor", "审计员", "AUDITOR", "Audit@123456"),
    ("platform", "平台管理员", "PLATFORM_ADMIN", "Platform@123456"),
]

DEMO_ELDERS = [
    {
        "elder_no": "DEMO-001", "name": "王秀兰", "gender": "female",
        "birth_date": datetime(1948, 3, 12), "room_no": "201",
        "chronic_conditions": [], "allergies": [], "dietary_restrictions": [],
        "swallowing_risk": "none", "risk_scenario": "LOW",
        "notes": f"体征平稳的老人演示档案。{SYNTHETIC_NOTICE}",
        "public_summary": "王奶奶（synthetic 演示数据），总体健康状况平稳。",
        "vitals": [
            {"systolic": 128, "diastolic": 76, "heart_rate": 72, "blood_glucose": 5.6, "temperature": 36.5, "spo2": 98},
            {"systolic": 132, "diastolic": 80, "heart_rate": 74, "blood_glucose": 5.8, "temperature": 36.6, "spo2": 97},
        ],
    },
    {
        "elder_no": "DEMO-002", "name": "李建国", "gender": "male",
        "birth_date": datetime(1945, 8, 25), "room_no": "105",
        "chronic_conditions": ["高血压", "2型糖尿病"], "allergies": ["海鲜"],
        "dietary_restrictions": ["糖尿病饮食"], "swallowing_risk": "low",
        "risk_scenario": "MEDIUM",
        "notes": f"血压血糖偏高的中风险演示档案；海鲜过敏用于膳食禁忌验证。{SYNTHETIC_NOTICE}",
        "public_summary": "李爷爷（synthetic 演示数据），血压血糖需按计划复测。",
        "vitals": [
            {"systolic": 155, "diastolic": 92, "heart_rate": 88, "blood_glucose": 9.8, "temperature": 36.8, "spo2": 96},
            {"systolic": 162, "diastolic": 95, "heart_rate": 90, "blood_glucose": 11.3, "temperature": 36.9, "spo2": 95},
        ],
    },
    {
        "elder_no": "DEMO-003", "name": "张桂英", "gender": "female",
        "birth_date": datetime(1942, 12, 3), "room_no": "302",
        "chronic_conditions": ["冠心病", "高血压"], "allergies": ["花生"],
        "dietary_restrictions": ["低盐饮食"], "swallowing_risk": "high",
        "risk_scenario": "HIGH",
        "notes": f"血氧偏低的高风险演示档案（触发 SPO2_LOW 规则）。{SYNTHETIC_NOTICE}",
        "public_summary": "张奶奶（synthetic 演示数据），健康状况需机构重点关注。",
        "vitals": [
            {"systolic": 148, "diastolic": 88, "heart_rate": 95, "blood_glucose": 6.2, "temperature": 37.1, "spo2": 90},
        ],
    },
]

DEMO_DOCS = [
    {
        "title": "演示文档：社区居家养老服务申请流程说明",
        "source": "机构内部演示资料（synthetic，不引用真实政府文件）",
        "content": """# 社区居家养老服务申请流程说明（演示文档）

## 一、申请条件
凡居住在本社区、年满 60 周岁的老年人，均可由本人或家属向康养服务中心提出居家养老服务申请。
申请时需提供老人身份证明、健康档案摘要以及紧急联系人信息。

## 二、办理流程
1. 提交申请：家属或本人携带材料到服务中心前台提交，或通过线上平台填写申请表。
2. 入户评估：护理评估员将在 5 个工作日内安排上门评估，确定护理等级与补贴档次。
3. 公示确认：评估结果在社区公示栏公示 3 个工作日，无异议后生效。
4. 签订协议：与服务中心签订服务协议，明确服务项目、频次与收费方式。
5. 开始服务：协议生效后 7 日内安排首次上门服务。

## 三、补贴标准说明（演示数值）
- 护理一级：每月补贴 400 元（演示数值，非真实政策）。
- 护理二级：每月补贴 300 元（演示数值）。
- 护理三级：每月补贴 200 元（演示数值）。
补贴按季度汇总发放至申请人指定账户。

## 四、变更与退出
老人健康状况变化时，家属可申请重新评估护理等级；连续 30 日未接受服务视为自动退出。

本流程说明仅用于本软件的功能演示。"""
    },
    {
        "title": "演示文档：养老机构护理等级评定参考要点",
        "source": "机构内部演示资料（synthetic，非临床标准）",
        "content": """# 养老机构护理等级评定参考要点（演示文档）

## 一、评定维度
护理等级评定参考以下维度：日常生活自理能力（ADL）、认知状态、慢病管理需求、
跌倒风险、吞咽风险以及皮肤压力性损伤风险。

## 二、等级划分（演示口径）
- 自理：能独立完成进食、穿衣、如厕等活动，仅需定期巡访。
- 半护理：部分活动需要协助，例如洗澡、穿衣需要辅助，每日巡视不少于 2 次。
- 全护理：大部分活动依赖护理人员，需按班次重点巡视并记录。

## 三、风险关注要求
1. 血氧饱和度持续低于 95%（演示阈值）的老人应列入每日重点观察名单。
2. 新入院老人 72 小时内完成跌倒风险与吞咽风险初筛。
3. 出现发热、意识变化、呼吸困难等描述时，应立即联系医护人员。
4. 本要点中的数值均为演示用途，机构实际标准以当地规范与医嘱为准。

## 四、记录与复评
护理等级每季度复评一次；发生重大健康事件后 1 周内复评。"""
    },
    {
        "title": "演示文档：老年人膳食营养与禁忌管理指引",
        "source": "机构内部演示资料（synthetic）",
        "content": """# 老年人膳食营养与禁忌管理指引（演示文档）

## 一、基本原则
老年人膳食应做到：食物多样、质地适宜、少量多餐、限盐限糖。
吞咽功能下降的老人应提供软食、糊状或半流质食物，避免坚果、整粒豆类与黏性食品。

## 二、常见禁忌管理
1. 过敏管理：确认老人过敏源后，相关食材及其衍生调味品一律不得出现在餐单中，
   例如海鲜过敏者禁用虾、蟹、贝类、鱼类及其汤汁。
2. 糖尿病饮食：控制精制糖摄入，主食粗细搭配，定量分餐。
3. 高血压饮食：每日食盐摄入建议不超过 5 克（演示数值），减少腌制食品。
4. 痛风饮食：避免动物内脏、浓肉汤与酒精类饮品。

## 三、营养配餐参考
早餐宜包含谷薯类、蛋类与奶类；午晚餐应包含蔬菜、优质蛋白与适量主食；
加餐可选用水果、酸奶。具体营养方案需由营养师结合老人体检结果确认。

## 四、执行要求
所有餐单执行前必须完成过敏与禁忌双重校验；发现冲突立即停止发放并报告营养师。"""
    },
]


def ensure_org(session) -> Organization:
    org = session.query(Organization).filter(Organization.code == "demo-org").first()
    if org is None:
        org = Organization(name="演示康养中心", code="demo-org",
                           description="仅用于软件演示的虚拟机构")
        session.add(org)
        session.flush()
    return org


def ensure_users(session, org: Organization) -> dict[str, User]:
    users: dict[str, User] = {}
    for username, display, role, password in DEMO_ACCOUNTS:
        user = session.query(User).filter(User.username == username).first()
        if user is None:
            user = User(
                org_id=org.id, username=username, display_name=display,
                role=role, password_hash=hash_password(password),
                must_change_password=True,
            )
            session.add(user)
            session.flush()
        users[role] = user
    return users


def ensure_rule_version(session, org: Organization) -> RiskRuleVersion:
    rv = session.query(RiskRuleVersion).filter(
        RiskRuleVersion.org_id == org.id, RiskRuleVersion.version_no == 1
    ).first()
    if rv is None:
        rv = RiskRuleVersion(
            org_id=org.id, version_no=1,
            rules=DEFAULT_RULES_DICT,
            status="active",
            remark="仅用于软件演示，非临床标准。所有阈值为演示数值，不能用于真实医疗判断。",
            activated_at=datetime.now(UTC),
        )
        session.add(rv)
        session.flush()
    return rv


def ensure_elders(session, org: Organization, users: dict) -> list[Elder]:
    caregiver = users["CAREGIVER"]
    org_admin = users["ORG_ADMIN"]
    family_user = users["FAMILY"]
    elders: list[Elder] = []
    for spec in DEMO_ELDERS:
        elder = session.query(Elder).filter(
            Elder.org_id == org.id, Elder.elder_no == spec["elder_no"]
        ).first()
        if elder is None:
            elder = Elder(
                org_id=org.id,
                elder_no=spec["elder_no"],
                name=spec["name"],
                gender=spec["gender"],
                birth_date=spec["birth_date"].date(),
                room_no=spec["room_no"],
                status="active",
                notes=spec["notes"],
                medical_history=spec["chronic_conditions"],
                chronic_conditions=spec["chronic_conditions"],
                allergies=spec["allergies"],
                dietary_restrictions=spec["dietary_restrictions"],
                swallowing_risk=spec["swallowing_risk"],
                special_care_notes="演示数据：请按机构流程处理。" if spec["risk_scenario"] == "HIGH" else None,
                public_summary=spec["public_summary"],
                latest_risk_level=spec["risk_scenario"],
                created_by=org_admin.id,
                updated_by=org_admin.id,
            )
            session.add(elder)
            session.flush()
            contact = FamilyContact(
                org_id=org.id, elder_id=elder.id,
                name=f"{spec['name']}的儿子", relation="son",
                phone="13800000000", email="family-demo@example.com",
                priority=1, enabled=True,
                channels=["email"],  # 未配置 SMTP 时任务将明确标记 unconfigured
            )
            session.add(contact)
            binding = session.query(ElderFamilyBinding).filter(
                ElderFamilyBinding.elder_id == elder.id,
                ElderFamilyBinding.user_id == family_user.id,
            ).first()
            if binding is None:
                session.add(ElderFamilyBinding(
                    org_id=org.id, elder_id=elder.id, user_id=family_user.id,
                    scope="summary", created_by=org_admin.id,
                ))
            session.flush()
        existing_refs = {
            v.external_ref for v in session.query(VitalSign).filter(
                VitalSign.elder_id == elder.id
            ).all()
        }
        for idx, v in enumerate(spec["vitals"]):
            ref = f"seed-{spec['elder_no']}-{idx}"
            if ref in existing_refs:
                continue
            session.add(VitalSign(
                org_id=org.id, elder_id=elder.id,
                measured_at=datetime.now(UTC) - timedelta(hours=24 * (len(spec["vitals"]) - idx)),
                systolic=v["systolic"], diastolic=v["diastolic"],
                heart_rate=v["heart_rate"], blood_glucose=v["blood_glucose"],
                temperature=v["temperature"], spo2=v["spo2"],
                source="seed", recorded_by=caregiver.id, external_ref=ref,
                note=SYNTHETIC_NOTICE,
            ))
        session.flush()
        elders.append(elder)
    return elders


def ensure_documents(session, org: Organization, users: dict) -> None:
    """演示文档登记入库并提交 outbox 索引任务。"""
    admin = users["ORG_ADMIN"]
    for spec in DEMO_DOCS:
        content_hash = hashlib.sha256(spec["content"].encode("utf-8")).hexdigest()
        dup = session.query(Document).filter(
            Document.org_id == org.id, Document.content_hash == content_hash
        ).first()
        if dup is None:
            doc = Document(
                org_id=org.id,
                title=spec["title"],
                doc_type="md",
                version_no=1,
                status="uploaded",
                source=spec["source"],
                content_hash=content_hash,
                uploaded_by=admin.id,
            )
            session.add(doc)
            session.flush()
            session.add(OutboxJob(
                task_type="index_document",
                payload={"document_id": doc.id, "org_id": org.id},
                unique_key=f"index_doc:{doc.id}",
            ))
    session.flush()


async def seed() -> None:
    settings = get_settings()
    engine = get_engine()
    from app.db.base import Base

    Base.metadata.create_all(engine)

    async with async_db_session() as session:
        org = ensure_org(session)
        users = ensure_users(session, org)
        ensure_rule_version(session, org)
        elders = ensure_elders(session, org, users)
        ensure_documents(session, org, users)
        print(f"机构: {org.name} ({org.code})")
        for role, user in users.items():
            print(f"  账号 {user.username} 角色 {role}")
        for elder in elders:
            print(f"  老人 {elder.elder_no} {elder.name} 风险 {elder.latest_risk_level}")
        print("演示文档已登记索引任务")
        print("全部演示账号均标记 must_change_password=True")

    try:
        from app.workers.outbox import run_outbox_worker_once

        processed = await run_outbox_worker_once()
        print(f"outbox 预处理任务数: {processed}")
    except Exception as exc:  # noqa: BLE001
        print(f"outbox 预处理跳过: {type(exc).__name__}")


if __name__ == "__main__":
    asyncio.run(seed())
