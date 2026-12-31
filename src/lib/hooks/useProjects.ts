import { useEffect, useState } from 'react';
import type { Project } from '../../types/project';
import { fetchPublicProjects } from '../apiClient';
import { showWithFallback } from '../showWithFallback';
import { STATIC_PROJECTS } from '../staticProjects';

interface ProjectsState {
  projects: Project[];
  loading: boolean;
  total: number;
}

export function useProjects(): ProjectsState {
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(
    () =>
      showWithFallback(fetchPublicProjects(), () => STATIC_PROJECTS, (data) => {
        setProjects(data);
        setLoading(false);
      }),
    []
  );

  return { projects, loading, total: projects.length };
}
