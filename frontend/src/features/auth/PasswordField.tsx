import { ActionIcon, TextInput, type TextInputProps } from '@mantine/core';
import { IconEye, IconEyeOff } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

// A shown password must not stay on screen.
const REVEAL_MS = 5_000;

export function PasswordField(props: Omit<TextInputProps, 'type' | 'rightSection'>) {
  const { t } = useTranslation();
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    if (!visible) return undefined;
    const timer = window.setTimeout(() => {
      setVisible(false);
    }, REVEAL_MS);
    return () => {
      window.clearTimeout(timer);
    };
  }, [visible]);

  const label = t(visible ? 'auth.hidePassword' : 'auth.showPassword');
  const Icon = visible ? IconEyeOff : IconEye;

  return (
    <TextInput
      {...props}
      type={visible ? 'text' : 'password'}
      autoCapitalize="none"
      spellCheck={false}
      rightSectionWidth={48}
      rightSection={
        <ActionIcon
          variant="subtle"
          color="gray"
          size={44}
          aria-label={label}
          title={label}
          onClick={() => {
            setVisible((shown) => !shown);
          }}
        >
          <Icon size={20} stroke={1.8} aria-hidden="true" />
        </ActionIcon>
      }
    />
  );
}
