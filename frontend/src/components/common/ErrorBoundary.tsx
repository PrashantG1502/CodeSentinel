import { Component, type ErrorInfo, type ReactNode } from 'react';
import { ErrorState } from '../states/ErrorState.tsx';

interface ErrorBoundaryProps {
  children: ReactNode;
  resetKey?: string;
}

interface ErrorBoundaryState {
  hasError: boolean;
  message: string;
}

/**
 * Top-level React error boundary preventing unexpected render exceptions from
 * blanking the entire application.
 */
export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = {
    hasError: false,
    message: '',
  };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return {
      hasError: true,
      message: error.message || 'An unexpected rendering error occurred.',
    };
  }

  componentDidCatch(_error: Error, _info: ErrorInfo): void {
    // Error details are surfaced cleanly via ErrorState without leaking internals.
  }

  componentDidUpdate(prevProps: ErrorBoundaryProps): void {
    if (this.state.hasError && prevProps.resetKey !== this.props.resetKey) {
      this.setState({ hasError: false, message: '' });
    }
  }

  render(): ReactNode {
    if (this.state.hasError) {
      return (
        <div className="cs-main-content">
          <ErrorState
            title="Unexpected application error"
            description={this.state.message}
            code="UI_RENDER_ERROR"
            onRetry={() => this.setState({ hasError: false, message: '' })}
          />
        </div>
      );
    }

    return this.props.children;
  }
}
