"""
EDITH - Memory Module
Stores conversation history and personal context
"""
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Optional
from sqlalchemy import create_engine, Column, Integer, String, DateTime, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

Base = declarative_base()

class Message(Base):
    __tablename__ = "messages"
    id = Column(Integer, primary_key=True)
    role = Column(String(20))
    content = Column(Text)
    timestamp = Column(DateTime, default=datetime.utcnow)
    session_id = Column(String(100))

class UserProfile(Base):
    __tablename__ = "user_profile"
    id = Column(Integer, primary_key=True)
    key = Column(String(100), unique=True)
    value = Column(Text)
    updated_at = Column(DateTime, default=datetime.utcnow)

class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"
    id = Column(Integer, primary_key=True)
    filename = Column(String(255), nullable=False)
    content = Column(Text, nullable=False)
    uploaded_at = Column(DateTime, default=datetime.utcnow)


class Memory:
    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            data_dir = os.environ.get("EDITH_DATA_DIR")
            if data_dir:
                Path(data_dir).mkdir(parents=True, exist_ok=True)
                db_path = str(Path(data_dir) / "edith_memory.db")
            else:
                db_path = str(Path(__file__).resolve().parents[2] / "edith_memory.db")
        self.engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(self.engine)
        Session = sessionmaker(bind=self.engine)
        self.session = Session()
        self._session_history = []  # In-memory for current session
        self.max_history = 20  # Keep last 20 messages in context

    def add_message(self, role: str, content: str, session_id: str = "default"):
        """Add message to memory"""
        msg = Message(role=role, content=content, session_id=session_id)
        self.session.add(msg)
        self.session.commit()

        # Also keep in-memory
        self._session_history.append({"role": role, "content": content})
        if len(self._session_history) > self.max_history:
            self._session_history = self._session_history[-self.max_history:]

    def get_history(self) -> list:
        """Get current session history"""
        return self._session_history.copy()

    def get_recent_messages(self, limit: int = 10) -> list:
        """Get recent messages from database"""
        messages = self.session.query(Message)\
            .order_by(Message.timestamp.desc())\
            .limit(limit)\
            .all()
        return [{"role": m.role, "content": m.content, "timestamp": str(m.timestamp)}
                for m in reversed(messages)]

    def save_user_fact(self, key: str, value: str):
        """Remember something about the user"""
        existing = self.session.query(UserProfile).filter_by(key=key).first()
        if existing:
            existing.value = value
            existing.updated_at = datetime.utcnow()
        else:
            profile = UserProfile(key=key, value=value)
            self.session.add(profile)
        self.session.commit()

    def get_user_fact(self, key: str) -> Optional[str]:
        """Recall something about the user"""
        profile = self.session.query(UserProfile).filter_by(key=key).first()
        return profile.value if profile else None

    def get_all_user_facts(self) -> dict:
        """Get all remembered user facts"""
        profiles = self.session.query(UserProfile).all()
        return {p.key: p.value for p in profiles}

    def clear_session(self):
        """Clear current session history"""
        self._session_history = []

    def search_history(self, query: str, limit: int = 5) -> list:
        """Search through conversation history"""
        messages = self.session.query(Message)\
            .filter(Message.content.contains(query))\
            .order_by(Message.timestamp.desc())\
            .limit(limit)\
            .all()
        return [{"role": m.role, "content": m.content} for m in messages]

    def add_knowledge_document(self, filename: str, content: str) -> dict:
        document = KnowledgeDocument(filename=filename, content=content)
        self.session.add(document)
        self.session.commit()
        return {"id": document.id, "filename": document.filename, "characters": len(content)}

    def list_knowledge_documents(self) -> list:
        documents = self.session.query(KnowledgeDocument).order_by(KnowledgeDocument.uploaded_at.desc()).all()
        return [{"id": doc.id, "filename": doc.filename, "characters": len(doc.content),
                 "uploaded_at": doc.uploaded_at.isoformat() if doc.uploaded_at else None}
                for doc in documents]

    def delete_knowledge_document(self, document_id: int) -> bool:
        document = self.session.query(KnowledgeDocument).filter_by(id=document_id).first()
        if not document:
            return False
        self.session.delete(document)
        self.session.commit()
        return True

    def retrieve_knowledge(self, query: str, max_chars: int = 7000) -> str:
        """Return keyword-matched excerpts from uploaded files for grounded answers."""
        stop_words = {"about", "after", "again", "also", "and", "are", "can", "could", "does", "explain",
                      "file", "from", "give", "have", "help", "into", "that", "the", "their", "them",
                      "then", "there", "these", "this", "what", "when", "where", "which", "with", "would"}
        terms = {word for word in re.findall(r"[\w'-]+", query.lower()) if len(word) >= 3 and word not in stop_words}
        if not terms:
            return ""

        documents = self.session.query(KnowledgeDocument).order_by(KnowledgeDocument.uploaded_at.desc()).limit(100).all()
        matches = []
        for document in documents:
            chunks = []
            for paragraph in re.split(r"\n\s*\n", document.content):
                paragraph = paragraph.strip()
                while len(paragraph) > 1400:
                    split_at = paragraph.rfind(" ", 0, 1400)
                    split_at = split_at if split_at > 500 else 1400
                    chunks.append(paragraph[:split_at].strip())
                    paragraph = paragraph[split_at:].strip()
                if paragraph:
                    chunks.append(paragraph)
            name = document.filename.lower()
            for chunk in chunks:
                lowered = chunk.lower()
                score = sum(min(lowered.count(term), 3) for term in terms)
                score += 2 * sum(1 for term in terms if term in name)
                if score:
                    matches.append((score, document.filename, chunk))

        matches.sort(key=lambda item: item[0], reverse=True)
        excerpts = []
        remaining = max_chars
        for _, filename, chunk in matches[:6]:
            excerpt = chunk[:min(1400, remaining)]
            if not excerpt:
                break
            excerpts.append(f"[Uploaded file: {filename}]\n{excerpt}")
            remaining -= len(excerpt)
            if remaining <= 0:
                break
        return "\n\n".join(excerpts)
