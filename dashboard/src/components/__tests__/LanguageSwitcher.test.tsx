import { describe, it, expect, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import i18n from '../../i18n';
import LanguageSwitcher from '../LanguageSwitcher';

function renderSwitcher() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={queryClient}>
      <LanguageSwitcher />
    </QueryClientProvider>,
  );
}

describe('LanguageSwitcher', () => {
  beforeEach(async () => {
    await i18n.changeLanguage('en');
  });

  it('switches between English, Japanese, and Simplified Chinese', async () => {
    renderSwitcher();

    const trigger = screen.getByRole('button', { name: /select language/i });
    expect(trigger).toHaveTextContent('English');

    fireEvent.click(trigger);
    fireEvent.click(screen.getByRole('option', { name: '日本語' }));

    await waitFor(() => {
      expect(i18n.language).toBe('ja');
    });

    fireEvent.click(screen.getByRole('button', { name: /言語を選択/i }));
    fireEvent.click(screen.getByRole('option', { name: '简体中文' }));

    await waitFor(() => {
      expect(i18n.language).toBe('zh-CN');
    });
  });
});
