import { useState } from 'react';
import {
  architectureLayers,
  architectureStats,
  astEngines,
  bridgeChannels,
  chapterPolicies,
  engineeringTabs,
  gatewayAndReleaseCards,
  intentSpecs,
  knowledgeAndMemoryCards,
  orchestrationPhases,
  transactionSteps,
} from './architecture_data';
import { Tabs } from './tabs';

export function ArchitectureSection() {
  const [selectedId, setSelectedId] = useState<string>(architectureLayers[0].id);
  const current = architectureLayers.find((layer) => layer.id === selectedId) ?? architectureLayers[0];

  return (
    <section id="architecture" className="section arch-section" aria-labelledby="arch-heading">
      <div className="container">
        <div className="section-heading">
          <p className="section-label">技术架构</p>
          <h2 id="arch-heading">三层隔离进程与确定性控制面</h2>
          <p>
            遵循「角色不携带权限、模型不直接写盘、确定性系统裁决、单调累积边界、人类确认落盘」五条工程信条，将交互界面、系统宿主与智能体运行时彻底解耦。
          </p>
        </div>

        <div className="arch-stats" aria-label="核心架构量化指标">
          {architectureStats.map((item) => (
            <div className="arch-stat" key={item.label}>
              <strong className="arch-stat-value">{item.value}</strong>
              <span className="arch-stat-label">{item.label}</span>
              <small className="arch-stat-detail">{item.detail}</small>
            </div>
          ))}
        </div>

        <div className="arch-topology">
          <div className="arch-stack" role="group" aria-label="系统进程拓扑层">
            {architectureLayers.slice(0, 3).map((layer, index) => (
              <div key={layer.id} className="arch-tier-block">
                <button
                  type="button"
                  className="arch-layer-card"
                  aria-pressed={current.id === layer.id}
                  aria-controls="arch-inspector"
                  onClick={() => setSelectedId(layer.id)}
                >
                  <div className="arch-layer-head">
                    <span className="arch-tier-tag">{layer.tier}</span>
                    <span className="arch-layer-badge">{layer.badge}</span>
                  </div>
                  <strong>{layer.title}</strong>
                  <small>{layer.stack}</small>
                </button>
                {index < 2 && (
                  <div className="arch-bridge" aria-label={bridgeChannels[index].name}>
                    <span className="arch-bridge-arrow" aria-hidden="true">↕</span>
                    <div>
                      <strong>{bridgeChannels[index].name}</strong>
                      <span>{bridgeChannels[index].spec}</span>
                    </div>
                  </div>
                )}
              </div>
            ))}

            <div className="arch-sub-grid" aria-label="受控隔离执行面">
              {architectureLayers.slice(3).map((layer) => (
                <button
                  key={layer.id}
                  type="button"
                  className="arch-layer-card arch-layer-sub"
                  aria-pressed={current.id === layer.id}
                  aria-controls="arch-inspector"
                  onClick={() => setSelectedId(layer.id)}
                >
                  <div className="arch-layer-head">
                    <span className="arch-tier-tag">{layer.tier}</span>
                  </div>
                  <strong>{layer.title}</strong>
                  <span className="arch-layer-badge">{layer.badge}</span>
                </button>
              ))}
            </div>
          </div>

          <aside id="arch-inspector" className="arch-inspector" aria-live="polite">
            <div className="arch-inspector-head">
              <span className="arch-tier-tag">{current.tier}</span>
              <span className="arch-layer-badge">{current.badge}</span>
            </div>
            <h3>{current.title}</h3>
            <p className="arch-inspector-stack">{current.stack}</p>
            <p className="arch-inspector-summary">{current.summary}</p>

            <div className="arch-inspector-block">
              <h4>核心源码模块</h4>
              <ul>
                {current.modules.map((mod) => (
                  <li key={mod}><code>{mod}</code></li>
                ))}
              </ul>
            </div>

            <div className="arch-inspector-block">
              <h4>进程与信任边界</h4>
              <ul>
                {current.boundaries.map((rule) => (
                  <li key={rule}>{rule}</li>
                ))}
              </ul>
            </div>

            <p className="arch-guarantee">
              <strong>核心保障</strong>
              <span>{current.guarantee}</span>
            </p>
          </aside>
        </div>
      </div>
    </section>
  );
}

function OrchestrationPanel() {
  return (
    <div className="eng-panel-stack">
      <div className="eng-banner">
        <div>
          <strong>硬预算与并发护栏</strong>
          <span>单次运行不可上调上限：12 次模型调用 · 30 次工具调用 · 2 轮自修复 · 64 步 · 900s 超时（挂起等待学生时自动冻结计时）</span>
        </div>
        <span className="eng-pill">10 种状态 · 11 类原因码</span>
      </div>

      <div className="phase-grid">
        {orchestrationPhases.map((group) => (
          <div className="phase-card" key={group.phase}>
            <h4>{group.phase}</h4>
            <ol className="node-list">
              {group.nodes.map((node) => (
                <li key={node.id}>
                  <code>{node.id}</code>
                  <p>{node.detail}</p>
                </li>
              ))}
            </ol>
          </div>
        ))}
      </div>

      <div className="intent-grid" aria-label="四意图分流与防幻觉机制">
        {intentSpecs.map((item) => (
          <div className="intent-card" key={item.intent}>
            <div className="intent-head">
              <code>{item.intent}</code>
              <span>{item.access}</span>
            </div>
            <strong>{item.schema}</strong>
            <p>{item.mechanism}</p>
          </div>
        ))}
      </div>
    </div>
  );
}

function AstPolicyPanel() {
  const [chapterId, setChapterId] = useState<string>(chapterPolicies[5].chapter);
  const current = chapterPolicies.find((item) => item.chapter === chapterId) ?? chapterPolicies[0];

  return (
    <div className="eng-panel-stack">
      <div className="policy-explorer">
        <div className="policy-explorer-head">
          <div>
            <h4>单调累积章节策略矩阵（ch01 ⊆ ch02 ⊆ … ⊆ ch10）</h4>
            <p>点击任意章节查看编译期不可变白名单：后章严格保留前章能力，绝不“学会了又被禁”，同时零宽容阻断未学超纲语法。</p>
          </div>
          <span className="eng-pill">CompiledPolicy · canonical_hash</span>
        </div>

        <div className="chapter-pills" role="group" aria-label="选择章节查看策略边界">
          {chapterPolicies.map((ch) => (
            <button
              key={ch.chapter}
              type="button"
              className="chapter-pill"
              aria-pressed={current.chapter === ch.chapter}
              onClick={() => setChapterId(ch.chapter)}
            >
              <span>{ch.chapter.toUpperCase()}</span>
              <small>{ch.name}</small>
            </button>
          ))}
        </div>

        <div className="chapter-policy-detail" aria-live="polite">
          <div className="chapter-policy-title">
            <div>
              <span className="chapter-tag">{current.chapter.toUpperCase()} · {current.name}</span>
              <h5>可写范围：<code>{current.scopes}</code></h5>
            </div>
          </div>
          <div className="policy-metrics">
            <div><strong>{current.htmlTags}</strong><span>HTML 标签</span></div>
            <div><strong>{current.cssProps}</strong><span>CSS 属性</span></div>
            <div><strong>{current.cssAt}</strong><span>CSS @规则</span></div>
            <div><strong>{current.jsNodes}</strong><span>JS AST 节点</span></div>
            <div><strong>{current.jsGlobals}</strong><span>JS 全局对象</span></div>
            <div><strong>{current.jsMembers}</strong><span>JS 安全成员</span></div>
          </div>
          <p className="policy-highlight">{current.highlight}</p>
        </div>
      </div>

      <div className="detail-card-grid">
        {astEngines.map((engine) => (
          <div className="detail-card" key={engine.lang}>
            <span className="detail-tag">{engine.parser}</span>
            <h4>{engine.lang}</h4>
            <ul>
              {engine.rules.map((rule) => (
                <li key={rule}>{rule}</li>
              ))}
            </ul>
          </div>
        ))}
      </div>
    </div>
  );
}

function TransactionalPanel() {
  return (
    <div className="eng-panel-stack">
      <ol className="tx-grid">
        {transactionSteps.map((item) => (
          <li className="tx-card" key={item.step}>
            <span className="tx-step">{item.step}</span>
            <h4>{item.title}</h4>
            <p>{item.detail}</p>
          </li>
        ))}
      </ol>
      <div className="eng-banner">
        <div>
          <strong>截断文件保护与不完整补丁防线</strong>
          <span>源码摘录超限记入 truncated_files，强制模型改用精确 search/replace 增量 edits；命中歧义或未找到直接退回自修复，避免部分替换写坏原文件。</span>
        </div>
        <span className="eng-pill">全拒零写盘 · 自动快照回滚</span>
      </div>
    </div>
  );
}

function KnowledgeMemoryPanel() {
  return (
    <div className="detail-card-grid">
      {knowledgeAndMemoryCards.map((card) => (
        <div className="detail-card" key={card.title}>
          <span className="detail-tag">{card.tag}</span>
          <h4>{card.title}</h4>
          <ul>
            {card.points.map((point) => (
              <li key={point}>{point}</li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}

function GatewaySandboxPanel() {
  return (
    <div className="detail-card-grid detail-card-grid-3">
      {gatewayAndReleaseCards.map((card) => (
        <div className="detail-card" key={card.title}>
          <span className="detail-tag">{card.tag}</span>
          <h4>{card.title}</h4>
          <ul>
            {card.points.map((point) => (
              <li key={point}>{point}</li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}

export function EngineeringSection() {
  const [active, setActive] = useState<string>(engineeringTabs[0].id);

  return (
    <section id="engineering" className="section eng-section" aria-labelledby="eng-heading">
      <div className="container">
        <div className="section-heading">
          <p className="section-label">核心细节</p>
          <h2 id="eng-heading">从语义编译到事务落盘的底层实现</h2>
          <p>
            深入五个工程子系统，查看 LangGraph 编排、AST 策略裁决、原子 Diff 事务、双语知识检索与模型网关适配如何协同工作。
          </p>
        </div>

        <div className="eng-board">
          <Tabs name="eng" label="工程子系统详情" tabs={engineeringTabs} active={active} onChange={setActive} />

          <div role="tabpanel" id="eng-panel-orchestration" aria-labelledby="eng-tab-orchestration" tabIndex={0} hidden={active !== 'orchestration'}>
            <div className="eng-panel"><OrchestrationPanel /></div>
          </div>

          <div role="tabpanel" id="eng-panel-ast-policy" aria-labelledby="eng-tab-ast-policy" tabIndex={0} hidden={active !== 'ast-policy'}>
            <div className="eng-panel"><AstPolicyPanel /></div>
          </div>

          <div role="tabpanel" id="eng-panel-transactional" aria-labelledby="eng-tab-transactional" tabIndex={0} hidden={active !== 'transactional'}>
            <div className="eng-panel"><TransactionalPanel /></div>
          </div>

          <div role="tabpanel" id="eng-panel-knowledge-memory" aria-labelledby="eng-tab-knowledge-memory" tabIndex={0} hidden={active !== 'knowledge-memory'}>
            <div className="eng-panel"><KnowledgeMemoryPanel /></div>
          </div>

          <div role="tabpanel" id="eng-panel-gateway-sandbox" aria-labelledby="eng-tab-gateway-sandbox" tabIndex={0} hidden={active !== 'gateway-sandbox'}>
            <div className="eng-panel"><GatewaySandboxPanel /></div>
          </div>
        </div>
      </div>
    </section>
  );
}
