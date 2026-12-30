// The report's PDF inside the page. The API forbids framing its own responses
// (frame-ancestors 'none'), so the file is fetched and shown from a local blob address.
import { Alert, Loader } from '@mantine/core';
import { useQuery } from '@tanstack/react-query';
import { useCallback } from 'react';
import { useTranslation } from 'react-i18next';

import classes from '@/features/barcode/barcode.module.css';

async function fetchPdf(url: string, signal: AbortSignal): Promise<Blob> {
  const response = await fetch(url, { credentials: 'same-origin', signal });
  if (!response.ok) throw new Error(String(response.status));
  return response.blob();
}

export function PdfView({ url, title }: { url: string; title: string }) {
  const { t } = useTranslation();
  // Never kept: a PDF is large and the file may change with the next action.
  const { data, isError } = useQuery({
    queryKey: ['barcode-pdf', url],
    queryFn: ({ signal }) => fetchPdf(url, signal),
    gcTime: 0,
    staleTime: 0,
  });
  // The blob address lives as long as the frame that shows it (a React 19 ref cleanup).
  const attach = useCallback(
    (frame: HTMLIFrameElement | null) => {
      if (!frame || !data) return undefined;
      const address = URL.createObjectURL(data);
      frame.src = address;
      return () => URL.revokeObjectURL(address);
    },
    [data],
  );

  if (isError) {
    return (
      <Alert color="clay" variant="light">
        {t('barcode.report.viewFailed')}
      </Alert>
    );
  }
  if (!data) return <Loader size="sm" aria-label={t('common.loading')} />;
  return <iframe ref={attach} className={classes.viewer} title={title} />;
}
