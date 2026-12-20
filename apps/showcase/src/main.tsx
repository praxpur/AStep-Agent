import { useState, type CSSProperties } from 'react';
import { createRoot } from 'react-dom/client';
import logoDark from '../../desktop/public/logo-dark.svg';
import logoLight from '../../desktop/public/logo-light.svg';
import { ThemePicker } from './theme';
import screenshot from './assets/workbench-demo.png';
import { getRoleTheme, RoleIcon } from '../../desktop/src/role_icons';
import { courseStages, roles } from './content';
import { ArchitectureSection, EngineeringSection } from './architecture';
import { Tabs } from './tabs';
import { Workbench } from './workbench';
import './style.css';

const projectName = '分阶约束·渐进引导：多智能体协同的前端开发智能助学环境';
const GITHUB_REPO_URL = 'https://github.com/praxpur/AStep-Agent';
const RELEASE_PAGE_URL = 'https://github.com/praxpur/AStep-Agent/releases/tag/v0.3.0';
const WINDOWS_INSTALLER_URL =
  'https://github.com/praxpur/AStep-Agent/releases/download/v0.3.0/FrontendLearningAgent-0.3.0-x64-setup.exe';

function GitHubIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
      <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8Z" />
    </svg>
  );
}

const workflow = [
  { icon: 'environment', title: '领取项目', description: '载入当章实训，在项目模板里明确这次要做出什么。' },
  { icon: 'layout', title: '编写与预览', description: '在编辑器里修改页面，保存后即时查看效果，切换视口检查排版。' },
  { icon: 'tutor', title: '先提问，再看方案', description: '助教先解释问题，确有修改需要时给出方案，由你决定是否生成代码。' },
  { icon: 'review', title: '逐项审阅并应用', description: '独立改动逐行选择，有依赖的代码按块确认，写入前重新校验所选改动。' },
];

function Brand() {
  return (
    <a className="brand" href="#top" aria-label={`${projectName}首页`}>
      <span className="brand-mark" aria-hidden="true">
        <img className="brand-logo-on-light" width="40" height="40" src={logoLight} alt="" />
        <img className="brand-logo-on-dark" width="40" height="40" src={logoDark} alt="" />
      </span>
      <strong lang="en">astep-agent</strong>
    </a>
  );
}

function Course() {
  const [active, setActive] = useState<string>(courseStages[0].id);
  return (
    <section id="course" className="section course-section" aria-labelledby="course-heading">
      <div className="container">
        <div className="section-heading">
          <p className="section-label">课程路径</p>
          <h2 id="course-heading">从 HTML 到网站发布</h2>
          <p>沿着唐诗专题站的项目线，逐步完成内容、样式、交互与发布。</p>
        </div>
        <div className="course-board">
          <Tabs name="course" label="课程阶段" tabs={courseStages} active={active} onChange={setActive} />
          {courseStages.map((stage) => (
            <div key={stage.id} role="tabpanel" id={`course-panel-${stage.id}`} aria-labelledby={`course-tab-${stage.id}`}
              tabIndex={0} hidden={active !== stage.id}>
              <div className="course-panel">
                <div className="course-intro"><h3>{stage.heading}</h3><p>{stage.description}</p></div>
                <ul className="chapter-list">
                  {stage.chapters.map((chapter) => (
                    <li key={chapter.number}>
                      <span className="chapter-number" aria-label={`第 ${Number(chapter.number)} 章`}>CH {chapter.number}</span>
                      <div>
                        <h4>{chapter.title}</h4>
                        <ul className="project-list">{chapter.projects.map((project) => <li key={project}>{project}</li>)}</ul>
                      </div>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

function RoleAtlas() {
  const [active, setActive] = useState<(typeof roles)[number]>(roles[1]);
  const theme = getRoleTheme(active.id);
  const roleStyle = { '--role-ink': theme.color, '--role-fill': theme.bg, '--role-line': theme.border } as CSSProperties;
  return (
    <section id="roles" className="section roles-section" aria-labelledby="roles-heading">
      <div className="container">
        <div className="section-heading">
          <p className="section-label">角色图谱</p>
          <h2 id="roles-heading">不同任务，找对助教</h2>
          <p>10 位章节助教与 3 位跨章协同角色，各自负责具体的学习任务。</p>
        </div>
        <div className="role-atlas">
          <div className="role-choices">
            {[{ name: '章节助教', items: roles.slice(0, 10) }, { name: '跨章协同', items: roles.slice(10) }].map((group) => (
              <div className="role-group" key={group.name}>
                <h3>{group.name}</h3>
                <div className="role-buttons">
                  {group.items.map((role) => {
                    const color = getRoleTheme(role.id);
                    const style = { '--role-ink': color.color, '--role-fill': color.bg, '--role-line': color.border } as CSSProperties;
                    return <button key={role.id} type="button" style={style} aria-pressed={active.id === role.id}
                      aria-controls="role-detail" onClick={() => setActive(role)}><RoleIcon roleId={role.id} />{role.name}</button>;
                  })}
                </div>
              </div>
            ))}
          </div>
          <div className="role-detail" id="role-detail" style={roleStyle} aria-live="polite">
            <div className="role-detail-title">
              <div className="role-emblem"><RoleIcon roleId={active.id} /></div>
              <div><span>{active.chapter}</span><h3>{active.name}</h3></div>
            </div>
            <h4>{active.task}</h4>
            <p>{active.description}</p>
          </div>
        </div>
      </div>
    </section>
  );
}

function App() {
  return (
    <div id="top">
      <a className="skip-link" href="#main">跳转到主要内容</a>
      <header className="site-header">
        <div className="container header-inner">
          <Brand />
          <nav className="site-nav" aria-label="网站导航">
            <a href="#features">功能介绍</a>
            <a href="#course">课程体系</a>
            <a href="#roles">角色图谱</a>
            <a href="#architecture">技术架构</a>
            <a href="#engineering">核心细节</a>
          </nav>
          <div className="header-actions">
            <a
              className="button header-button header-github"
              href={GITHUB_REPO_URL}
              target="_blank"
              rel="noopener noreferrer"
              aria-label="访问 GitHub 开源仓库"
            >
              <GitHubIcon />
              <span>GitHub</span>
            </a>
            <ThemePicker />
            <a className="button header-button" href="/workbench/">进入工作台</a>
          </div>
        </div>
      </header>
      <main id="main">
        <section className="hero" aria-labelledby="hero-heading">
          <div className="container">
            <div className="hero-grid">
              <div className="hero-content">
                <p className="hero-kicker"><span aria-hidden="true" />《Web 前端开发》配套教学工具</p>
                <h1 id="hero-heading" aria-label={projectName}>
                  <span className="hero-title-prefix">分阶约束·渐进引导：</span>
                  <span className="hero-title-line">多智能体协同的</span>
                  <span className="hero-title-line">前端开发智能助学环境</span>
                </h1>
                <p className="hero-description">面向前端课程与自学的 AI 助学工作台。从写下第一行 HTML 到发布完整网站，在项目实训中练习编码、即时预览，并获得分章助教指导。</p>
                <div className="hero-actions">
                  <a className="button button-primary" href="/workbench/">打开在线工作台</a>
                  <a
                    className="button button-secondary"
                    href={WINDOWS_INSTALLER_URL}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    Windows 桌面版 (v0.3.0)
                  </a>
                  <a
                    className="button button-secondary button-with-icon"
                    href={GITHUB_REPO_URL}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    <GitHubIcon />
                    <span>GitHub 仓库</span>
                  </a>
                  <a className="button button-secondary" href="#features">了解项目</a>
                </div>
              </div>
              <figure className="hero-visual">
                <div className="hero-image">
                  <div className="hero-workbench">
                    <div className="hero-screenshot"><img src={screenshot} width="1279" height="750" fetchPriority="high" alt="唐代诗人首页实训的项目文件、代码编辑区和网页预览" /></div>
                    <div className="hero-assistance">
                      <strong>助教协作流程</strong>
                      <ol><li>学生先提问</li><li>看方案后选择生成</li><li>逐项确认 Diff</li></ol>
                    </div>
                  </div>
                </div>
                <figcaption>桌面工作台实景与助教流程</figcaption>
              </figure>
            </div>
            <div className="scope" aria-label="项目覆盖范围">
              <div><strong>10</strong><span>章课程 <small>HTML 到网站发布</small></span></div>
              <div><strong>13</strong><span>个实训项目 <small>从单页到专题站</small></span></div>
              <div><strong>13</strong><span>位 AI 助教 <small>章节教学与跨章协作</small></span></div>
            </div>
          </div>
        </section>

        <section id="features" className="section workflow-section" aria-labelledby="workflow-heading">
          <div className="container">
            <div className="section-heading">
              <p className="section-label">功能介绍</p>
              <h2 id="workflow-heading">从提问到审阅的实训流程</h2>
              <p>学 HTML 时先把结构写对，再逐步加入 CSS 和 JavaScript。助教根据章节给出诊断与提示，代码改动由学生审阅确认。</p>
            </div>
            <ol className="workflow-list">
              {workflow.map((step) => (
                <li key={step.icon}>
                  <div className="step-icon"><RoleIcon roleId={step.icon} /></div>
                  <h3>{step.title}</h3>
                  <p>{step.description}</p>
                </li>
              ))}
            </ol>
            <p className="workflow-note"><strong>学习过程有记录</strong>采纳 AI 生成的代码，学习画像会标为「在提示下完成」。</p>
          </div>
        </section>

        <Course />
        <RoleAtlas />
        <section className="section demo-section" aria-labelledby="demo-heading">
          <div className="container demo-section-inner">
            <div className="section-heading">
              <p className="section-label">功能演示</p>
              <h2 id="demo-heading">看看 AI 建议如何变成代码改动</h2>
              <p>用一个唐诗网页做示例。先向助教提问、查看方案，再决定是否生成。生成后，分别审阅每行或每组关联改动。</p>
              <p className="demo-section-cta"><a className="button button-primary" href="/workbench/">打开在线工作台 →</a></p>
            </div>
            <div className="workbench-wrap"><Workbench /></div>
          </div>
        </section>
        <ArchitectureSection />
        <EngineeringSection />
        <section id="download" className="section download-section" aria-labelledby="download-heading">
          <div className="container">
            <div className="download-card">
              <div className="download-copy">
                <p className="section-label">下载与开源</p>
                <h2 id="download-heading">本地桌面版与开源仓库</h2>
                <p>支持离线优先的 Windows 桌面安装版，也可以直接在浏览器中打开在线工作台体验。</p>
              </div>
              <div className="download-links">
                <a
                  className="download-item download-item-primary"
                  href={WINDOWS_INSTALLER_URL}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  <strong>下载 Windows 安装包 (.exe)</strong>
                  <span>v0.3.0 · 约 334 MB · x64</span>
                </a>
                <a
                  className="download-item"
                  href={RELEASE_PAGE_URL}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  <strong>Release 说明与 SHA256 校验</strong>
                  <span>查看 v0.3.0 更新内容与校验摘要</span>
                </a>
                <a
                  className="download-item"
                  href={GITHUB_REPO_URL}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  <strong className="inline-icon"><GitHubIcon /><span>GitHub 开源仓库</span></strong>
                  <span>praxpur/AStep-Agent</span>
                </a>
              </div>
            </div>
          </div>
        </section>
      </main>
      <footer className="site-footer">
        <div className="container footer-inner">
          <Brand />
          <div className="footer-links">
            <a href={GITHUB_REPO_URL} target="_blank" rel="noopener noreferrer">GitHub 仓库</a>
            <a href={WINDOWS_INSTALLER_URL} target="_blank" rel="noopener noreferrer">桌面版下载 (v0.3.0)</a>
            <a href="/workbench/">在线网页工作台</a>
          </div>
          <a href="#top">返回顶部</a>
        </div>
      </footer>
    </div>
  );
}

createRoot(document.getElementById('root')!).render(<App />);
