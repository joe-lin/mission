"""共识原文与元数据，1:1 挂 mission · prd.md 2.3 · 9.3.4 A 组。"""
from sqlalchemy import CheckConstraint, ForeignKey, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from . import Base


class MissionConsensus(Base):
    __tablename__ = "mission_consensus"

    mission_id: Mapped[int] = mapped_column(
        ForeignKey("mission.id", ondelete="CASCADE"), primary_key=True
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    role_count: Mapped[int] = mapped_column(Integer, nullable=False)
    agreement_pct: Mapped[int] = mapped_column(Integer, nullable=False)
    rounds: Mapped[int] = mapped_column(Integer, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    __table_args__ = (
        CheckConstraint("version >= 1", name="ck_mission_consensus_version"),
    )
