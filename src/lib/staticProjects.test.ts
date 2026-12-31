import { describe, expect, it } from 'vitest';
import { STATIC_PROJECTS, findStaticProject, getStaticProjectDetail } from './staticProjects';

const files = import.meta.glob<string>('../data/readmes/*.md', { query: '?raw', import: 'default', eager: true });

describe('backup copy of the projects', () => {
  it('shows every project with its own README and never with another one', async () => {
    expect(Object.keys(files).length).toBeGreaterThan(40);
    for (const project of STATIC_PROJECTS) {
      const own = files[`../data/readmes/${project.name}.md`] ?? null;
      const detail = await getStaticProjectDetail(project.slug);

      expect(detail?.name).toBe(project.name);
      expect(detail?.readme_markdown ?? null, project.name).toBe(own);
    }
  });

  it('tells apart addresses that differ only in punctuation', () => {
    expect(findStaticProject('quiz_app')?.name).toBe('Quiz_app');
    expect(findStaticProject('quiz-app')?.name).toBe('QUIZ-APP');
  });

  it('still finds a project whose address was rewritten with dashes', () => {
    expect(findStaticProject('new-quiz-app')?.name).toBe('new_quiz_app');
    expect(findStaticProject('health-insurance-pricing')?.name).toBe('Health_Insurance_Pricing');
    expect(findStaticProject('yok-boyle-proje')).toBeUndefined();
  });
});
