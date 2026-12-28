import { useDebouncedValue } from '@mantine/hooks';
import { useState } from 'react';

export interface ListState {
  search: string;
  setSearch: (value: string) => void;
  archived: boolean;
  setArchived: (value: boolean) => void;
  page: number;
  setPage: (value: number) => void;
  /** Back to the first page, after a filter changed. */
  restart: () => void;
  /** The query parameters every master-data list takes. */
  params: { q?: string; archived?: 'true'; page?: number };
  /** Something narrows the list, so an empty one is not "nothing yet". */
  narrowed: boolean;
}

export function useListState(): ListState {
  const [search, setSearch] = useState('');
  const [q] = useDebouncedValue(search.trim(), 300);
  const [archived, setArchived] = useState(false);
  const [page, setPage] = useState(1);

  return {
    search,
    setSearch: (value) => {
      setSearch(value);
      setPage(1);
    },
    archived,
    setArchived: (value) => {
      setArchived(value);
      setPage(1);
    },
    page,
    setPage,
    restart: () => setPage(1),
    params: {
      ...(q !== '' && { q }),
      ...(archived && { archived: 'true' as const }),
      ...(page > 1 && { page }),
    },
    narrowed: q !== '' || archived,
  };
}
