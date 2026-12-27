import { useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router';

import { useAuthLogout } from '@/api/generated/auth/auth';
import { endSession } from '@/features/auth/session';
import { errorCode } from '@/i18n/errors';

export function useSignOut() {
  const client = useQueryClient();
  const navigate = useNavigate();

  const leave = () => {
    endSession(client);
    void navigate('/login', { replace: true });
  };

  // A failed sign-out keeps the person signed in and says so: the computer may be shared.
  const logout = useAuthLogout({
    mutation: {
      onSuccess: leave,
      onError: (error) => {
        if (errorCode(error) === 'not_authenticated') leave();
      },
    },
  });

  return {
    signOut: () => {
      logout.mutate();
    },
    isPending: logout.isPending,
    error: logout.error,
  };
}
