# AI Career Gap Analyzer

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    React + Next.js Frontend              │
│  ┌──────────┐ ┌──────────┐ ┌─────────┐ ┌────────────┐  │
│  │ Dashboard │ │ Upload   │ │ Chatbot │ │  Roadmap   │  │
│  │ Chart.js  │ │ Parser   │ │ GPT-4   │ │  Generator │  │
│  └──────────┘ └──────────┘ └─────────┘ └────────────┘  │
└────────────────────────┬────────────────────────────────┘
                         │ REST API
┌────────────────────────┴────────────────────────────────┐
│                   FastAPI Backend                        │
│  ┌──────────┐ ┌──────────┐ ┌─────────┐ ┌────────────┐  │
│  │ Resume   │ │ Gap      │ │ Skill   │ │  Roadmap   │  │
│  │ Parser   │ │ Detector │ │ Matcher │ │  Engine    │  │
│  │ spaCy+NER│ │DistilBERT│ │ S-BERT  │ │  GPT-4     │  │
│  └──────────┘ └──────────┘ └─────────┘ └────────────┘  │
└──────┬──────────────┬──────────────┬────────────────────┘
       │              │              │
  ┌────┴────┐   ┌─────┴────┐  ┌─────┴─────┐
  │ MongoDB │   │PostgreSQL│  │ Pinecone  │
  │ Chats   │   │ Skills   │  │ Vectors   │
  └─────────┘   └──────────┘  └───────────┘
```

## Stack
- **Frontend**: React 18, TypeScript, Chart.js, TailwindCSS
- **Backend**: Python FastAPI, spaCy, sentence-transformers, DistilBERT
- **Databases**: MongoDB (chat history), PostgreSQL (job market data)
- **AI**: OpenAI GPT-4, Pinecone vector store
- **Deployment**: Docker Compose
