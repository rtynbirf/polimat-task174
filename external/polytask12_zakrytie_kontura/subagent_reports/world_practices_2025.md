# Мировые практики для «проверяемого LLM-ассистента» — веб-исследование

**Task ID:** 2-c · **Дата отчёта:** 2026-11-05 · **Метод:** прямое открытие источников (HTTP-GET) + поиск через Google News RSS / HN Algolia / arXiv API.
**Правило достоверности:** цитируются только источники, фактически открытые в ходе этой сессии; всё, что не удалось открыть/проверить, помечено **UNKNOWN**.

---

## 1. MCP — Model Context Protocol (Anthropic)

**ЧТО.** Открытый протокол соединения LLM-приложений с инструментами и данными: `tools/list` (обнаружение инструментов), `tools/call`, ресурсы, промпты, OAuth 2.1-авторизация, elicitation (запрос уточнений у пользователя), extensions, реестр серверов.
**Статус и вехи (все проверены открытием страниц):**
- Протокол представлен Anthropic в ноябре 2024; **спецификация дошла до версии 2026-07-28 (latest)**; предыдущие: 2024-11-05, 2025-03-26, 2025-06-18, 2025-11-25. В 2026-07-28 experimental-«tasks» вынесены из ядра в официальное расширение `io.modelcontextprotocol/tasks` (поллинг `tasks/get` + `tasks/update`).
- **OpenAI принял MCP** — TechCrunch, 26.03.2025.
- **Google (DeepMind/Gemini) принял MCP** — TechCrunch, 09.04.2025.
- **9 декабря 2025** Anthropic передала MCP в **Agentic AI Foundation (AAIF)** под Linux Foundation; учредительные проекты — MCP (Anthropic), goose (Block), AGENTS.md (OpenAI). OpenAI — со-основатель AAIF.
- **MCP Registry (preview)** — открытый каталог/API публичных серверов, анонс 08.09.2025 на blog.modelcontextprotocol.io.
- Проблема безопасности tool-surface: The Register, 16.04.2026 — «Anthropic won't own MCP 'design flaw' putting 200K servers at risk, researchers say» (текст статьи открыть не удалось — антибот-стена; заголовок/дата подтверждены через HN Algolia → детали **UNKNOWN**).

**ЗРЕЛОСТЬ: 5/5** (де-факто индустриальный стандарт, независимое управление через Linux Foundation).

**ИСТОЧНИКИ:**
- https://modelcontextprotocol.io/specification/latest (открыт 2026-11-05; версия 2026-07-28 «latest»)
- https://modelcontextprotocol.io/specification/2026-07-28/changelog (tasks→extension)
- https://modelcontextprotocol.io/specification/2026-07-28/server/tools (`tools/list` discovery, annotations)
- https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization (OAuth 2.1)
- https://www.anthropic.com/news/donating-the-model-context-protocol-and-establishing-of-the-agentic-ai-foundation (2025-12-09)
- https://techcrunch.com/2025/03/26/openai-adopts-rival-anthropics-standard-for-connecting-ai-models-to-data/ (2025-03-26)
- https://techcrunch.com/2025/04/09/google-says-itll-embrace-anthropics-standard-for-connecting-ai-models-to-data/ (2025-04-09)
- https://blog.modelcontextprotocol.io/ (выхлоп: «2025-09-08-mcp-registry-preview», «Registry in preview: an open catalog and API…»)

**МАППИНГ НА НАШ СТЕК.** MCP `tools/list` — это **только «DECLARED»-часть** нашего Capability Discovery: сервер декларирует инструменты, но никто криптографически не проверяет, что наблюдаемое поведение совпадает с декларацией. Наша матрица DECLARED/OBSERVED/VERIFIED с ownership-правилом идёт дальше стандарта. Registry — публичный аналог «какого агента/сервера мы вообще верифицируем». OAuth 2.1-авторизация MCP — готовый каркас для делегирования agent→tool (см. §9). «Design flaw» с переиспользованием имён серверов (200K серверов) — прямой аргумент зачем нужен VERIFIED-статус с привязкой к подписанному источнику, а не к имени.

---

## 2. OpenTelemetry GenAI semantic conventions

**ЧТО.** Стандартные схемы телеметрии для GenAI: спаны, события, метрики. Ключевой сдвиг 2025–2026: конвенции выделены в отдельный репозиторий `open-telemetry/semantic-conventions-genai` (старые страницы opentelemetry.io помечены «has moved and is no longer maintained in this repository»). Статус документов — **Development** (не Stable). Есть отдельные конвенции для **агентных спанов** (`create_agent`, `invoke_agent`, `execute_tool`) и для **MCP** (`mcp.method.name`, `mcp.request.id`, `mcp.resource.uri`, `mcp.protocol.version`, метрики `mcp.server.operation.duration` и др.).
Атрибуты агент-трейсов: `gen_ai.agent.id/name/version/description`, `gen_ai.conversation.id`, `gen_ai.operation.name`, `gen_ai.tool.call.arguments/id/result`, `gen_ai.tool.definitions`, `gen_ai.input/output.messages(_ref)`, `gen_ai.data_source.id` и пр. В реестре ~62 атрибута `gen_ai.*`.

**ЗРЕЛОСТЬ: 3/5** (широко внедряется вендорами наблюдаемости, но формальный статус Development; agent-часть моложе).

**ИСТОЧНИКИ:**
- https://opentelemetry.io/docs/specs/semconv/gen-ai/ (открыт; meta: «GenAI semantic conventions have moved to the OpenTelemetry GenAI semantic conventions repository»)
- https://opentelemetry.io/docs/specs/semconv/registry/attributes/gen-ai/ (реестр атрибутов)
- https://github.com/open-telemetry/semantic-conventions-genai (README, schema TODO)
- https://raw.githubusercontent.com/open-telemetry/semantic-conventions-genai/main/docs/gen-ai/README.md (**Status: Development**; список: Client Inference, Retrieval, Agent spans, MCP…)
- https://raw.githubusercontent.com/open-telemetry/semantic-conventions-genai/main/docs/gen-ai/gen-ai-agent-spans.md (атрибуты агент-спанов; **Status: Development**)
- https://raw.githubusercontent.com/open-telemetry/semantic-conventions-genai/main/docs/gen-ai/mcp.md (атрибуты mcp.*; **Status: Development**)

**МАППИНГ НА НАШ СТЕК.** OTel GenAI — это **«receipts без подписи»**: те же поля (кто, какой tool, аргументы, результат, conversation id), но без hash/nonce/epoch и без гарантий неизменяемости. Наши receipts стоит **эмитировать в OTel-совместимом виде** (receipt → span/event с атрибутами `gen_ai.*`/`mcp.*`), а подпись/hash добавить как расширение — получим совместимость с whole observability-экосистемой бесплатно. OTel не решает вопрос «кто владелец инструмента» — поле `gen_ai.data_source.id` есть, ownership-правила нет.

---

## 3. Agent-observability платформы: LangSmith / Langfuse / Arize Phoenix

**ЧТО.**
- **LangSmith** (LangChain): трейсинг ранов, feedback (дискретные/непрерывные оценки рана), metadata, tags, датасеты/эвалы.
- **Langfuse**: опенсорсная (self-host доступна), **нативно потребляет OpenTelemetry** (страница «OpenTelemetry (OTEL) for LLM Observability»), трейсы + эвалы + prompt-менеджмент; есть **Audit Logs** — «immutable records of all significant activities within your Langfuse organization and projects» (аудит *административных* действий организации, не криптографические квитанции по трейсам).
- **Arize Phoenix**: OTel/OpenInference-нативная платформа (подтверждено README Phoenix: «built on OpenTelemetry… vendor, language, and framework agnostic»; экосистема OpenInference-инструментаций).

**ЗРЕЛОСТЬ: 4/5** (категория зрелая и коммерчески массовая). **Signed receipts / криптографический audit trail — НЕ найдено** ни в одной из трёх документаций (проверено поиском по открытым страницам; отсутствие подтверждено только по этим страницам).

**ИСТОЧНИКИ:**
- https://docs.smith.langchain.com/observability/concepts (трейсы, Feedback, Metadata, Tags)
- https://langfuse.com/docs (трейсы, Evals, Prompt Management)
- https://langfuse.com/docs/opentelemetry/get-started (OTEL ingestion)
- https://langfuse.com/docs/administration/audit-logs (Audit Logs — иммутабельные записи активности)
- https://langfuse.com/self-hosting
- https://raw.githubusercontent.com/Arize-ai/phoenix/main/README.md (OpenTelemetry, vendor-agnostic)
- https://raw.githubusercontent.com/Arize-ai/openinference/main/README.md (экосистема инструментаций)

**МАППИНГ.** Всё это — **mutable traces**: платформа хранит, но не подписывает и не гарантирует third-party verifiability. Именно эту дыру закрывают наши receipts (и свежая академика: NovaFabric, §10). Langfuse Audit Logs — заимствовать паттерн именования/покрытия («все значимые действия»), но у нас уровень — каждое действие агента, а не действия над проектом.

---

## 4. Guardrails / runtime-политики (authority/scope)

**ЧТО.**
- **OpenAI Agents SDK — Guardrails**: input guardrails (на входе, «run in 3 steps», параллельное выполнение) и output guardrails (на финальном выводе), механизм **tripwire** — срабатывание мгновенно прерывает агента.
- **Claude / Anthropic — права инструментов**: Claude Code/Agent SDK — **Allow/Deny/Ask rules** с glob-паттернами по имени инструмента (например, `Bash(npm run build)`); страница «Configure permissions».
- **Anthropic — Advanced Tool Use** (24.11.2025): **Programmatic Tool Calling** (оркестрация инструментов кодом вместо отдельных API round-trip'ов), **Tool Search** (динамическая загрузка определений инструментов; агент видит подмножество каталога).
- **NVIDIA NeMo Guardrails**: типы рельс — **Input rails, Output rails, Dialog rails, Retrieval rails, Execution rails**, язык Colang (1.0/2.x).
- Anthropic Engineering «Code execution with MCP» (04.11.2025): агент исполняет код, работающий с MCP-серверами; сокращение token-овсти 150,000 → 2,000 на примере — меняет саму модель tool-surface.

**ЗРЕЛОСТЬ: 4/5** (все крупные вендоры шипят; но модель везде — allow/deny-списки и tripwires).

**ИСТОЧНИКИ:**
- https://openai.github.io/openai-agents-python/guardrails/
- https://docs.claude.com/en/api/agent-sdk/permissions (Allow and deny rules, tool-name globs)
- https://www.anthropic.com/news/advanced-tool-use (2025-11-24)
- https://www.anthropic.com/engineering/code-execution-with-mcp (2025-11-04)
- https://raw.githubusercontent.com/NVIDIA/NeMo-Guardrails/main/README.md (Colang, типы rails)

**МАППИНГ.** Мировая практика отвечает на вопрос «что разрешено» списками правил, но **не формализует «кто уполномочен» (authority) как проверяемый протокол**. Наши риск-классы A–D + ownership-правило + зафиксированные в receipt'ах решения — уровень формализации выше. Заимствовать: (а) трёхуровневую модель **Allow/Deny/Ask** как UX-язык для ритуала; (б) идею **tripwire** — мгновенное прерывание при нарушении; (в) Tool Search как управление surface'ом (меньше DECLARED-инструментов = меньше площадь атаки).

---

## 5. Sandbox-исполнение агентов

**ЧТО.**
- **E2B**: изолированные облачные песочницы для кода агентов; инфраструктура — **Firecracker microVM** (собственный блог «Firecracker vs QEMU»); баннер сайта: «2 billion sandboxes run on E2B».
- **Anthropic computer-use (reference impl.)**: агента и контейнер с GUI — в **Docker-контейнере** «with minimal privileges to prevent direct system attacks or accidents», X11+VNC, один контейнер на сессию.
- **Amazon Bedrock AgentCore**: управляемые **Code Interpreter** и **Browser** примитивы, «Isolated cloud network» — песочницы как облачный сервис для агентов.

**ЗРЕЛОСТЬ: 4/5** (категория коммерчески зрелая; изоляция в основном контейнеры/microVM, но **не attested** — песочница не выдаёт подписанных доказательств того, что в ней произошло).

**ИСТОЧНИКИ:**
- https://e2b.dev/docs
- https://e2b.dev/blog/firecracker-vs-qemu (Firecracker)
- https://raw.githubusercontent.com/anthropics/anthropic-quickstarts/main/computer-use-demo/README.md (Docker, minimal privileges, X11+VNC)
- https://aws.amazon.com/bedrock/agentcore/ (Browser/Code Interpreter, isolated cloud network)
- https://docs.aws.amazon.com/bedrock-agentcore/latest/devguide/code-interpreter.html

**МАППИНГ.** Изоляция side effects через микроVM/контейнер — стандарт; у нас это должен быть **уровень CAS-исполнения**, который к тому же **подписывает результат** (receipt о команде, stdin/stdout hash). Мир даёт изоляцию, но не «свидетельство из песочницы» — комбинация sandbox + receipts = заимствовать их инфраструктуру, добавив нашу подпись.

---

## 6. Аттестация исполнения: TEE, attested receipts, proof of execution

**ЧТО.**
- **AWS Nitro Enclaves**: «Nitro Enclaves also supports an attestation feature, which allows you to verify an enclave's identity» + криптографическая attestation интегрирована с AWS KMS (KMS-ключ можно отпустить только под конкретный enclave).
- **Google Cloud Confidential VMs**: **Intel TDX** и **AMD SEV-SNP** (memory-encryption/изоляция, whitepapers).
- **Anthropic «Confidential Inference via Trusted Virtual Machines»** (18.06.2025): инференс Claude внутри TEE; «loader server… running our signed and reviewed code», remote attestation «that the loader server is isolated the way we expect».
- **Google Private AI Compute** (блог Google, 11.11.2025): облачные AI-функции с hardware-isolation и ephemeral-данными.
- **Стипендиат-практика attested receipts для действий агентов — НЕ найдена**: аттестация применяется к конфиденциальности инференса, а не как подпись за каждое действие агента. Ближайшее — исследовательские работы (§10: NovaFabric, PCM) и коммерческие «audit trails» без TEE.

**ЗРЕЛОСТЬ: 3/5** (TEE-аттестация как примитив — зрелая; «attested agent actions» — ранняя/исследовательская).

**ИСТОЧНИКИ:**
- https://docs.aws.amazon.com/enclaves/latest/user/nitro-enclave.html (attestation, KMS)
- https://cloud.google.com/confidential-computing/confidential-vm/docs/about-cvm (Intel TDX, AMD SEV-SNP)
- https://www.anthropic.com/research/confidential-inference-trusted-vms (2025-06-18; через HN Algolia URL+дата, страница открыта)
- https://blog.google/technology/ai/google-private-ai-compute/ (2025-11-11)
- https://cloud.google.com/blog/products/confidential-computing/verifiable-trust-in-the-ai-era-confidential-computing (2026-06-23; тело JS-рендерится, содержание по заголовку/дате — детали UNKNOWN)
- https://www.nccgroup.com/research-blog/public-report-google-private-ai-compute-review/ (2025-11-12; через HN Algolia — независимый аудит практики Google)

**МАППИНГ.** Практика «attested receipts» в мировом мейнстриме **отсутствует** — это наша уникальность. Но строительные блоки зрелы: наш подписант receipts можно завернуть в Nitro Enclave/TDX c remote attestation (по образцу Anthropic/Google), и тогда третья сторона может проверить: «эта подпись сделана кодом X внутри аттестованного окружения Y». Ownership-правило может энфорситься политикой KMS-ключа (ключ шифрования данных доступен только enclave'у, чья attestation соответствует заявленному владельцу).

---

## 7. Content provenance: C2PA

**ЧТО.** C2PA — стандарт криптографически подписанных манифестов происхождения контента (Content Credentials, консорциум Adobe/Microsoft/Intel/ BBC и др.). Актуальная спецификация — **2.3** (страница спецификации открыта; «This version introduces several new features and enhancements…»). Применение к ИИ-контенту: OpenAI включал C2PA-метаданные в изображения DALL·E 3 (ChatGPT/API) ещё в феврале 2024 (подтверждено через HN Algolia: твит OpenAI от 06.02.2024 + освещение).
**Применение C2PA к артефактам ИИ-агентов (файлы, отчёты, код-диффы) — НЕ найдено** в открытых источниках этой сессии (адресной страницы «C2PA for agents» не существует — UNKNOWN/отсутствие).

**ЗРЕЛОСТЬ: 3/5** (спека зрелая, экосистема большая для медиа; для агент-артефактов — 0 практики).

**ИСТОЧНИКИ:**
- https://c2pa.org/ (Content Credentials, «nutrition label for digital content», ссылка на 2.3)
- https://c2pa.org/specifications/specifications/2.3/specs/C2PA_Specification.html
- https://contentcredentials.org/
- OpenAI DALL·E 3 + C2PA: твит OpenAI 2024-02-06 `https://twitter.com/OpenAI/status/1754930271970005161` (URL получен и датирован через HN Algolia; сам твит не открывался)

**МАППИНГ.** C2PA — готовый **транспорт для наших receipts на уровне артефактов**: манифест с подписью+хэшем уже стандартизован, есть верификаторы. Наши epoch/nonce можно класть в C2PA claims. Отличие: C2PA доказывает «кто и как создал артефакт», но не «был ли агент уполномочен» — эта логика остаётся в нашем ownership-правиле.

---

## 8. Регуляторика: EU AI Act (логирование/прослеживаемость, дедлайны)

**ЧТО.**
- **Ст. 12** (high-risk): провайдеры обязаны вести логи — «Automatically Generated Logs… facilitate the traceability of the functioning of a high-risk AI system» в течение всей жизни системы.
- **Ст. 50** (прозрачность): синтетический вывод (audio/image/video/text) должен быть в **machine-readable формате и детектируемым как искусственно сгенерированный**; маркировка deep fake; информирование людей, взаимодействующих с ИИ.
- **Исходный таймлайн**: 02.08.2025 — обязательства GPAI (модели на рынке до этой даты должны были предпринять шаги к комплаенсу); 02.08.2026 — общее применение (вкл. Annex III high-risk); 02.08.2027 — high-risk в продукции Annex I.
- **⚠️ Изменения 2026 — Digital Omnibus on AI**: согласован парламентом/советом (июнь 2026), **вступил в силу ~конец июля–начало августа 2026**: дедлайн Annex III high-risk перенесён с 02.08.2026 на **02.12.2027**; для high-risk внутри регулируемых продуктов (Annex I) — на **02.08.2028**; «delay does not extend to most of the AI Act's transparency obligations» (льготный период лишь 4 месяца для machine-readable marking у generative AI, уже на рынке до 02.08.2026); новые запреты (манипуляция интимными изображениями/CSAM) — с **02.12.2026**.
- **GPAI Code of Practice** опубликован Комиссией **10.07.2025**.
- Происхождение: Regulation (EU) 2024/1689 (сама EUR-Lex в этой сессии не открывалась; требования взяты из зеркал, открытых ниже).

**ЗРЕЛОСТЬ: 4/5** (обязательства вступили в силу и enforcement уже начался; но правила меняются на ходу).

**ИСТОЧНИКИ:**
- https://artificialintelligenceact.eu/article/12/ (Automatically Generated Logs, traceability)
- https://artificialintelligenceact.eu/article/50/ (machine-readable, detectable as artificially generated)
- https://artificialintelligenceact.eu/implementation-timeline/ (2 Aug 2025/2026/2027)
- https://www.natlawreview.com/article/eu-digital-omnibus-ai-enters-force (02.12.2027, 02.08.2028, 02.12.2026, «delay does not extend to most… transparency»)
- https://iapp.org/news/a/rewriting-the-rules-of-ai-targeted-eu-ai-act-amendments-in-the-digital-omnibus-on-ai (2026-08-05; «Delayed deadlines for high-risk AI systems and for watermarking AI-generated content»)
- https://digital-strategy.ec.europa.eu/en/policies/contents-code-gpai (GPAI Code of Practice, published on July 10, 2025)

**МАППИНГ.** Регулятор требует ровно того, что мы строим: **автоматически генерируемые логи** (ст. 12 ≈ наши receipts, причём наше требование сильнее — signed/verifiable), **machine-readable маркировку синтетики** (ст. 50 ≈ C2PA/подписанные артефакты), **человеческий надзор** (≈ наш ритуал с Ask-шагами). «Agentic»-системы прямо не выделены в ст. 12/50 (специфических agent-требований в открытых страницах не нашёл — UNKNOWN) — наши receipts можно позиционировать как комплаенс-надмножество с запасом на будущие agent-правила.

---

## 9. Agent identity: SPIFFE/SPIRE, OAuth-делегирование

**ЧТО.**
- **SPIFFE**: стандарт сквозной рабочей идентичности для workloads — «SPIFFE ID and Verifiable Identity Document (SVID)», выдача/ротация SVID, mTLS между workloads. Документация зрелая.
- **OAuth 2.0 Token Exchange — RFC 8693** (rfc-editor): формальный механизм делегирования токенов (impersonation/delegation), применимый к цепочке agent→tool.
- **MCP Authorization**: спецификация 2026-07-28 стандартизует **OAuth 2.1** (включая Resource Requests и dynamic client registration) — де-факто главный «agent↔tool identity» стек 2026.
- **Auth0 (коммерческая практика)**: отдельный продукт для AI-агентов — «fine-grained authorization, audit trails, and identity verification for agent actions».
- IETF **WIMSE** (Workload Identity in Multi System Environments): существует WG по workload identity, черновики по s2s-протоколу упоминаются, но datatracker/ietf.org отдали Cloudflare-челлендж — содержимое черновиков **UNKNOWN**.

**ЗРЕЛОСТЬ: 3/5** (SPIFFE/OAuth — зрелые примитивы; их связка именно для агентов — ранняя, стандартизация в движении).

**ИСТОЧНИКИ:**
- https://spiffe.io/docs/latest/spiffe-about/overview/
- https://www.rfc-editor.org/rfc/rfc8693.html (OAuth 2.0 Token Exchange)
- https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization (OAuth 2.1)
- https://auth0.com/ai («fine-grained authorization, audit trails, and identity verification for agent actions»)
- https://www.ietf.org/wg/wimse/about/ (403/Cloudflare → UNKNOWN)

**МАППИНГ.** Наша машина-слой (receipts + capability matrix) должна опираться на эти примитивы: **SVID/SPIService-идентичность подписанта receipts**, **RFC 8693 token exchange** для делегирования прав агента инструментам, OAuth 2.1-поток MCP для транспорта. Ownership-правило нашего стека логично реализовывать как claim'ы в делегируемом токене (кто-владеет → кто-может-делегировать), чего ни SPIFFE, ни MCP сами не специфицируют.

---

## 10. Академическое: verifiable agents / auditability / provenance (2025–2026)

**ЧТО.** Волна работ конца 2025 — 2026 года прямо про нашу нишу (все — через arXiv API, с ID и датами):
- **PCM: A Proof-Carrying Message Protocol for Verifiable Multi-Agent Communication** (2610.39109, 2026-10-29): «A2A и MCP аутентифицируют канал, но отправитель — сомнительная сторона; prompt-injected агент может отмывать fabricated facts и authority» → протокол, где сообщение несёт доказательства. *Прямо обосновывает наши receipts.*
- **NovaFabric: Tamper-Evident, Replayable Evidence for Autonomous AI Agent Runs** (2609.12582, 2026-09-11): «Agent-observability platforms capture traces, but a trace is mutable… Regulation (EU AI Act, ISO 42001, NIST AI RMF) presumes records an independent party can…» → tamper-evident, replayable evidence. *Прямой конкурент/предшественник receipts.*
- **Provable Authority: A Protocol for Verifiable Authority Resolution and Control Across Human, Organizational, and Agentic Transactions** (2610.22899, 2026-10-16): верифицируемое разрешение полномочий «человек→организация→агент» на конкретную транзакцию. *Ближайший аналог нашего ownership-правила.*
- **Cartograph: Federated Tool Discovery with Operator-Attested Retrieval for AI Agents** (2609.30293, 2026-09-13): federated MCP-прокси, operator-attested retrieval, progressive disclosure O(k). *Ближайший аналог VERIFIED в capability discovery.*
- **Proof-of-Agentness: Towards Verifying Agents on the Web** (2610.35288, 2026-10-26): как веб-сервисам различать легитимных агентов от ботов/скриптов. *Аналог нашего age-gate/ритуала, с другой стороны.*
- **Post-Audit Mirage: Identifiability Limits of Offline Agent Verification** (2610.31130, 2026-10-22): офлайн-верификация принципиально ограничена — safe/harmful жизненные циклы дают идентичные verifier-visible evidence. *Важное предостережение для нашего ритуала.*
- **Holding Agents Accountable with Verifiable Agent Insurance (VAI)** (2610.18230, 2026-10-13): страховка как механизм пост-фактум восстановления вреда.
- **Mycelium: A Meta-Study of Hallucination Detection Across Provenance, Typology, and Granularities** (2610.33608, 2026-10-25): мета-обзор детекции галлюцинаций через provenance/типологию/гранулярность.
- **YouRA: A Persistent-State Architecture for Evidence-Traceable Autonomous Research Agents** (2610.01097, 2026-10-01): evidence-traceable агенты.
- **From Benchmarks to Behaviors: A Framework for Auditing AI Agents** (2611.03939, 2026-11-02) и **Adaptive Probe Design for Auditing AI Agents** (2610.34751, 2026-10-26): активное аудит-направление.
- **Agentic process evidence** (2610.40071, 2026-10-29): свидетельства процессов, где агенты — «ephemeral» участники SDLC.
- **Enforcing Accountable Disclosure in Confidential AI** (2611.05971, 2026-11-04): accountable disclosure поверх confidential AI.

**ЗРЕЛОСТЬ: 3/5 по активности** (направление взорвалось в 2026), **0/5 по стандартизации** (нет ни одной из них в статусе стандарта).

**ИСТОЧНИКИ:** arXiv API (export.arxiv.org), запросы от 2026-11-05: `all:"verifiable agents"`, `all:"agent auditability" OR all:"auditing AI agents"`, `all:"hallucination" AND all:"provenance"`, `all:"attestation" AND all:"AI agents"`. URL-шаблон: `https://arxiv.org/abs/<ID>` (ID и даты выше — из выдачи API).

**МАППИНГ.** Мы не одни: PCM/NovaFabric/Provable Authority независимо воспроизводят мотивацию нашего машинного слоя. Критично взять из Post-Audit Mirage требование: верификация должна опираться на **fresh evidence из рантайма** (наши epoch/nonce как раз это дают), а не только на офлайн-повторный аудит.

---

## НАШИ УНИКАЛЬНОСТИ (не найдено в мировых практиках этой сессии)

1. **Подписанные receipts на каждое действие агента (hash/nonce/epoch) как первичный слой, а не надстройка.** Все observability-платформы (§3) хранят mutable-трейсы без подписи; Anthropic/Google аттестуют окружение инференса (§6), а не действия; в науке ближайшее — NovaFabric/PCM (статьи, не стандарты). Комбинация «receipt = hash + nonce + epoch + capability-контекст» как обязанность машины — не найдена.
2. **Capability matrix DECLARED/OBSERVED/VERIFIED с ownership-правилом.** MCP даёт только declared-поверхность (`tools/list` + Registry); Cartograph (operator-attested retrieval) и Provable Authority — самое близкое, но на уровне прототипов. Формализованного «правила владения» (кто имеет право декларировать возможность для инструмента/источника) в стандартах нет.
3. **Epoch и статусы UNKNOWN/STALE/CONTESTED как first-class.** Нигде не найдено стандартной конструкции «данные/правила устаревают/оспариваются с привязкой к эпохе» (OTel schema URL даже TODO; MCP версионирует спецификацию, но не данные агента).
4. **Ритуал пользователя (5–6 шагов верификации агента) как явный UX-протокол.** Ближайшее: Allow/Deny/Ask в Claude Code (§4) и C2PA-верификаторы контента — но «регламентированная церемония проверки агента человеком перед допуском» не стандартизована. (Оговорка: Post-Audit Mirage предупреждает, что офлайн-ритуал без свежих рантайм-доказательств обманчив.)
5. **Риск-классы A–D, связанные с разрешением authority.** Guardrails-фреймворки работают списками разрешений; формализованная привязка «класс риска → кто и как может уполномочить» найдена только в исследовательской работе Provable Authority.

## ЗАИМСТВОВАТЬ (топ-5)

1. **OTel GenAI-совместимость receipts**: эмитировать наши receipts как OTel span'ы/события с атрибутами `gen_ai.agent.*`, `gen_ai.tool.call.*`, `mcp.*` (репозиторий semantic-conventions-genai, статус Development), подпись/hash — как дополнительные атрибуты-расширения. Совместимость с LangSmith/Langfuse/Phoenix получим без переписывания.
2. **TEE-обёртка для подписанта receipts**: Nitro Enclaves (аттестация + KMS-политика «ключ доступен только enclave'у») или GCP Confidential VM на Intel TDX — по образцу Anthropic Confidential Inference и Google Private AI Compute. Ownership-правило энфорсить KMS-политикой.
3. **C2PA-манифесты как носитель provenance артефактов**: подписывать итоговые артефакты агента (файлы/отчёты) манифестами C2PA 2.3 (claims + hash), внутрь класть epoch/nonce; верификация — готовыми Content Credentials-тулингом.
4. **OAuth 2.1 (MCP) + RFC 8693 Token Exchange + SPIFFE/SVID**: стандартный делегирующий identity-стек для agent→tool; claims о владении (наш ownership) — внутрь токена; SVID — для идентичности самого подписанта receipts.
5. **UX-паттерны guardrails**: трёхуровневые **Allow/Deny/Ask**-правила (Claude Code) + **tripwire**-прерывание (OpenAI Agents SDK) как исполнительный механизм ритуала; Tool Search/Programmatic Tool Calling (Anthropic) — для минимизации DECLARED-поверхности; при этом учесть «Post-Audit Mirage» — верификация только по свежим, подписанным и от эпохи-привязанным доказательствам.

---

### Приложение: сводная таблица направлений

| # | Направление | Зрелость 1–5 | Ключевой URL (открыт) |
|---|---|---|---|
| 1 | MCP | 5 | https://modelcontextprotocol.io/specification/latest |
| 2 | OTel GenAI semconv | 3 | https://github.com/open-telemetry/semantic-conventions-genai |
| 3 | Agent-observability | 4 | https://langfuse.com/docs/opentelemetry/get-started |
| 4 | Guardrails/runtime | 4 | https://openai.github.io/openai-agents-python/guardrails/ |
| 5 | Sandbox-исполнение | 4 | https://e2b.dev/blog/firecracker-vs-qemu |
| 6 | TEE/attestation | 3 | https://www.anthropic.com/research/confidential-inference-trusted-vms |
| 7 | C2PA | 3 | https://c2pa.org/specifications/specifications/2.3/specs/C2PA_Specification.html |
| 8 | EU AI Act | 4 | https://artificialintelligenceact.eu/implementation-timeline/ |
| 9 | Agent identity | 3 | https://spiffe.io/docs/latest/spiffe-about/overview/ |
| 10 | Академика verifiable agents | 3 | https://arxiv.org/abs/2610.39109 (PCM) |

### Ограничения достоверности (UNKNOWN-лист)
- Тело статьи The Register об MCP «design flaw» (16.04.2026) — антибот-стена; заголовок/дата — через HN Algolia.
- Тело Google Cloud blog «Verifiable trust in the AI era…» (23.06.2026) — JS-рендер; факт публикации — через Google News RSS.
- Черновики IETF WIMSE — Cloudflare-403; содержимое UNKNOWN.
- Документация Arize Phoenix на arize.com — Cloudflare-403; статус взят из GitHub README.
- Наличие практики «attested receipts для действий агентов» у коммерческих платформ — отрицательный результат по открытым документациям; отсутствие за пределами проверенных страниц — UNKNOWN.
