import { createContext, type ReactElement } from 'react';
import type { Project } from './types';

export interface ClassroomRecorderLike {
  matches(projectId: string): boolean;
  select(file: string, text: string, revision?: string): void;
  version(file: string, text: string): string | undefined;
  saved(file: string, version: string | undefined, operationId: string, trigger: 'student' | 'automatic'): void;
  gap(reason: string): void;
  boundary(): Promise<void>;
}

export const ClassroomProcess = createContext<ClassroomRecorderLike | null>(null);

export function trackMonaco(_editor: unknown, _getTarget: () => unknown): () => void {
  return () => {};
}

export function QuickClass({ workbench }: { workbench: ReactElement }): ReactElement {
  return workbench;
}

export function ClassroomExperiment(_props: {
  project: Project | null;
  assignmentId: string;
  disabled: boolean;
  atBoundary: (submit: () => Promise<void>) => Promise<void>;
}): ReactElement | null {
  return null;
}
