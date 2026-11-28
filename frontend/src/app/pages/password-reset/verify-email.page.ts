import { ChangeDetectionStrategy, Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { toApiError } from '../../core/api-error';
import { AuthService } from '../../core/auth.service';
import { IconComponent } from '../../shared/components/icon/icon';

type VerifyState = 'checking' | 'done' | 'invalid' | 'failed';

@Component({
  selector: 'app-verify-email-page',
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [RouterLink, IconComponent],
  templateUrl: './verify-email.page.html',
  styleUrl: '../login/login.page.css',
})
export class VerifyEmailPage {
  readonly auth = inject(AuthService);
  readonly state = signal<VerifyState>('checking');
  readonly failure = signal('');

  constructor() {
    const router = inject(Router);
    const destroyRef = inject(DestroyRef);
    const token = inject(ActivatedRoute).snapshot.queryParamMap.get('token') ?? '';
    if (!token) {
      this.state.set('invalid');
      return;
    }
    // Take the token out of the address bar and the history right away.
    void router.navigate([], { queryParams: {}, replaceUrl: true });
    this.auth
      .verifyEmail(token)
      .pipe(takeUntilDestroyed(destroyRef))
      .subscribe({
        next: () => this.state.set('done'),
        error: (error: unknown) => {
          const apiError = toApiError(error);
          if (apiError.code === 'verify_token_invalid') {
            this.state.set('invalid');
          } else {
            this.failure.set(apiError.message);
            this.state.set('failed');
          }
        },
      });
  }
}
