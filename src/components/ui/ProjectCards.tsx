import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, ExternalLink } from 'lucide-react';
import { GithubIcon } from './Icons';
import { fileUrl } from '../../lib/apiClient';
import { useTranslation } from '../../lib/i18n/LanguageContext';
import type { Project } from '../../types/project';
import aiMediumShot from '../../assets/projects/ai-medium.webp';
import beaconShot from '../../assets/projects/beacon.webp';
import skillIdentityShot from '../../assets/projects/skill-identity.webp';

const detailPath = (project: Project) => `/projects/${project.slug || project.name}`;
const projectTitle = (project: Project) => project.display_name || project.name;

function getProjectScreenshot(project: Project): string {
  if (project.image_url && !project.image_url.includes('opengraph')) {
    return fileUrl(project.image_url);
  }
  const key = (project.slug || project.name || '').toLowerCase();
  if (key.includes('staj22001') || key.includes('beacon') || key.includes('rag')) {
    return beaconShot;
  }
  if (key.includes('skill-identity') || key.includes('identity')) {
    return skillIdentityShot;
  }
  if (key.includes('medium') || key.includes('ai-medium') || key.includes('creator')) {
    return aiMediumShot;
  }
  return project.image_url || '';
}

interface ProjectLinksProps {
  project: Project;
  readme: string;
  demo: string;
  code: string;
  /** README'si olmayan projede bağlantının yerine yazılır */
  noReadme?: string;
}

const ProjectLinks: React.FC<ProjectLinksProps> = ({ project, readme, demo, code, noReadme }) => {
  const demoUrl = project.demo_url || project.homepage;
  const linkClass = 'inline-flex items-center gap-1.5 text-ink-2 transition-colors hover:text-ink';

  return (
    <div className="mt-auto flex flex-wrap items-center gap-x-4 gap-y-2 pt-5 text-sm font-semibold">
      {project.has_readme === true ? (
        <Link to={detailPath(project)} className="inline-flex items-center gap-1.5 text-accent transition-colors hover:text-accent-deep">
          <span>{readme}</span>
          <ArrowRight className="h-4 w-4" />
        </Link>
      ) : (
        noReadme && <span className="font-normal text-ink-3">{noReadme}</span>
      )}
      {demoUrl && (
        <a href={demoUrl} target="_blank" rel="noopener noreferrer" className={linkClass}>
          <span>{demo}</span>
          <ExternalLink className="h-3.5 w-3.5" />
        </a>
      )}
      {project.github_url && (
        <a href={project.github_url} target="_blank" rel="noopener noreferrer" className={linkClass}>
          <GithubIcon className="h-4 w-4" />
          <span>{code}</span>
        </a>
      )}
    </div>
  );
};

/** Ana sayfadaki öne çıkan proje: üstte ekran görüntüsü, altta kısa metin. */
export const FeaturedProjectCard: React.FC<{ project: Project }> = ({ project }) => {
  const { t } = useTranslation();
  const screenshot = getProjectScreenshot(project);

  return (
    <article className="flex flex-col overflow-hidden rounded-2xl border border-rule bg-surface-card shadow-md">
      <Link to={detailPath(project)} className="flex aspect-[16/11] items-center justify-center overflow-hidden bg-paper-sunk p-5">
        {screenshot ? (
          <img src={screenshot} alt={projectTitle(project)} loading="lazy" className="max-h-full w-full rounded-lg object-contain" />
        ) : (
          <span className="font-mono text-sm text-ink-3">{project.name}</span>
        )}
      </Link>
      <div className="flex flex-1 flex-col p-6">
        <h3 className="font-display text-xl font-semibold tracking-tight text-ink">
          <Link to={detailPath(project)}>{projectTitle(project)}</Link>
        </h3>
        <p className="mt-2 line-clamp-3 text-sm leading-relaxed text-ink-2">{project.description || project.readme_summary}</p>
        {!!project.features?.length && (
          <ul className="mt-3 list-disc space-y-1 pl-4 text-xs leading-relaxed text-ink-2 marker:text-accent">
            {project.features.slice(0, 3).map((feature) => (
              <li key={feature}>{feature}</li>
            ))}
          </ul>
        )}
        <ProjectLinks
          project={project}
          readme={t.featured.architectureReadme}
          noReadme={t.featured.readmeMissing}
          demo={t.featured.liveDemo}
          code="GitHub"
        />
      </div>
    </article>
  );
};

/** Projeler sayfasındaki yalın kart. */
export const ProjectCard: React.FC<{ project: Project }> = ({ project }) => {
  const { t } = useTranslation();

  return (
    <article className="neo-card flex h-full flex-col p-6">
      <h2 className="font-display text-lg font-semibold text-ink">
        <Link to={detailPath(project)}>{projectTitle(project)}</Link>
      </h2>
      <p className="mt-2 line-clamp-3 text-sm leading-relaxed text-ink-2">{project.description || project.readme_summary}</p>
      <p className="mt-3 text-xs text-ink-3">{(project.tech_stack || []).slice(0, 4).join(', ')}</p>
      <ProjectLinks project={project} readme={t.projects.readme} demo={t.projects.demo} code={t.projects.code} />
    </article>
  );
};
