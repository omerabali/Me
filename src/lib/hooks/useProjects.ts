import { useEffect, useState } from 'react';
import type { Project } from '../../types/project';
import { fetchPublicProjects } from '../apiClient';
import { showWithFallback } from '../showWithFallback';
import { STATIC_PROJECTS } from '../staticProjects';

interface ProjectsState {
  projects: Project[];
  loading: boolean;
  /** Yedek liste eskimiş olabilir: sunucu yanıt verene kadar null kalır. */
  total: number | null;
}

export function useProjects(): ProjectsState {
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [answered, setAnswered] = useState(false);

  useEffect(() => {
    let active = true;
    const request = fetchPublicProjects();
    const stop = showWithFallback(request, () => STATIC_PROJECTS, (data) => {
      setProjects(data);
      setLoading(false);
    });
    const done = () => active && setAnswered(true);
    request.then(done, done);
    return () => {
      active = false;
      stop();
    };
  }, []);

  return { projects, loading, total: answered && !loading ? projects.length : null };
}
