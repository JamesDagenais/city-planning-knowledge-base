#Main skills from the job description

##Core technical stack

  - Python – the primary language for automation logic and API glue code
  - n8n – visual workflow orchestration; the backbone of the automation platform
  - API architecture – REST APIs, webhooks, connecting SaaS endpoints to each other
  - RAG – connecting LLMs to proprietary data sources (documents, databases)
  - Vector databases – embeddings, semantic search, building a "universal memory"
  - Applied LLM engineering – reasoning chains / multi-step agent workflows using existing models (explicitly not model training)

##Automation engineering practices

  - End-to-end workflow design: intake → processing → output → feedback loop
  - Modular, reusable architecture (shared components across departments, no "reinventing the wheel")
  - Monitoring and success metrics: ROI, time saved, reliability
  - AI governance: guardrails, validation, human-in-the-loop approval gates

##Business & stakeholder skills

  - Discovery and prioritization: impact-vs-effort evaluation, ROI thinking
  - Product mindset: internal tools treated as products, "ship in 2 weeks" pragmatism
  - Systems thinking: seeing the company as interconnected data flows
  - Change management: enabling non-technical "AI champions" to use the automations
  - Communicating technical concepts to non-technical stakeholders

##What your portfolio project must prove
###JD requirement
	
###What the project needs to demo
- Python + n8n + APIs	A working orchestration stack with real API calls
- RAG + vector DB	LLM answering questions over a proprietary document set, with citations
- Reasoning chains	A multi-step LLM workflow, not just single prompts
- Modularity	Shared components reused by 2–3 different workflows
- Monitoring	A dashboard with time saved / cost / accuracy metrics
- Governance	Guardrails, validation, an approval step before actions execute (PERMISSIONS)
- Change agent	A clean README and short walkthrough written for non-technical readers

##Project idea: Knowledge base

- Data - generate some example documents, 50, or use some of my old documents just as an example
- RAG layer - chunk, embed, store in a vector DB; answer queries with citations
- Reasoning chain - multi agent workflow, need to think about common queries. Might need to pick a specific business as an example just so I have a direction to tailor the product.
- Orchestration - n8n worklows handling document intake (upload trigger) -> document processing, auto embedding, update dashboard view etc.
- Metrics page - time saved per document, cost per run, accuracy vs. maual baseline
- Presentation layer - Github repo, short demo video, 1 page case study with ROI number (infographic type shit)
