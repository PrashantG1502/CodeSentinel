import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { App } from './App.tsx';

describe('App foundation', () => {
  it('renders the CodeSentinel foundation heading', () => {
    render(
      <MemoryRouter>
        <App />
      </MemoryRouter>,
    );

    expect(screen.getByRole('heading', { name: 'CodeSentinel' })).toBeInTheDocument();
  });
});
