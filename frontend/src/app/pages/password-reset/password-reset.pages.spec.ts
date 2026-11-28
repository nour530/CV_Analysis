import { TestBed } from '@angular/core/testing';
import { ActivatedRoute, convertToParamMap, provideRouter, Router } from '@angular/router';
import { of, throwError } from 'rxjs';
import { vi } from 'vitest';
import { ApiError } from '../../core/api-error';
import { AuthService } from '../../core/auth.service';
import { ForgotPasswordPage } from './forgot-password.page';
import { ResetPasswordPage } from './reset-password.page';
import { VerifyEmailPage } from './verify-email.page';

function setup(token: string | null, auth: Partial<Record<keyof AuthService, unknown>>) {
  TestBed.configureTestingModule({
    providers: [
      provideRouter([]),
      { provide: AuthService, useValue: { isAuthenticated: () => false, ...auth } },
      {
        provide: ActivatedRoute,
        useValue: { snapshot: { queryParamMap: convertToParamMap(token ? { token } : {}) } },
      },
    ],
  });
  const router = TestBed.inject(Router);
  const navigate = vi.spyOn(router, 'navigate').mockResolvedValue(true);
  return { navigate };
}

function type(element: HTMLElement, selector: string, value: string): void {
  const input = element.querySelector<HTMLInputElement>(selector)!;
  input.value = value;
  input.dispatchEvent(new Event('input'));
}

const invalidLink = new ApiError({ status: 400, code: 'reset_token_invalid', message: 'Invalid link.' });

describe('Password reset and email confirmation pages', () => {
  beforeEach(() => TestBed.resetTestingModule());

  it('forgot password: shows the server answer after sending', () => {
    const requestPasswordReset = vi.fn(() => of('If an account uses this address, a reset link is on its way.'));
    setup(null, { requestPasswordReset });
    const fixture = TestBed.createComponent(ForgotPasswordPage);
    fixture.detectChanges();
    const element = fixture.nativeElement as HTMLElement;
    type(element, '#forgot-email', ' a@example.com ');
    element.querySelector('form')!.dispatchEvent(new Event('submit'));
    fixture.detectChanges();
    expect(requestPasswordReset).toHaveBeenCalledWith('a@example.com');
    expect(element.textContent).toContain('a reset link is on its way');
    expect(element.querySelector('form')).toBeNull();
  });

  it('reset password: removes the token from the address, sends it, then goes to sign in', () => {
    const confirmPasswordReset = vi.fn(() => of(undefined));
    const { navigate } = setup('tok-123', { confirmPasswordReset });
    const fixture = TestBed.createComponent(ResetPasswordPage);
    fixture.detectChanges();
    expect(navigate).toHaveBeenCalledWith([], { queryParams: {}, replaceUrl: true });

    const element = fixture.nativeElement as HTMLElement;
    type(element, '#reset-password', 'Another-Horse-7-Staple');
    type(element, '#reset-confirm', 'Another-Horse-7-Staple');
    element.querySelector('form')!.dispatchEvent(new Event('submit'));
    expect(confirmPasswordReset).toHaveBeenCalledWith('tok-123', 'Another-Horse-7-Staple');
    expect(navigate).toHaveBeenLastCalledWith(['/login'], { queryParams: { reset: '1' } });
  });

  it('reset password: does not send mismatched passwords', () => {
    const confirmPasswordReset = vi.fn(() => of(undefined));
    setup('tok-123', { confirmPasswordReset });
    const fixture = TestBed.createComponent(ResetPasswordPage);
    fixture.detectChanges();
    const element = fixture.nativeElement as HTMLElement;
    type(element, '#reset-password', 'Another-Horse-7-Staple');
    type(element, '#reset-confirm', 'Another-Horse-7-Stapl');
    element.querySelector('form')!.dispatchEvent(new Event('submit'));
    expect(confirmPasswordReset).not.toHaveBeenCalled();
  });

  it('reset password: an expired link offers a new one', () => {
    setup('old', { confirmPasswordReset: vi.fn(() => throwError(() => invalidLink)) });
    const fixture = TestBed.createComponent(ResetPasswordPage);
    fixture.detectChanges();
    const element = fixture.nativeElement as HTMLElement;
    type(element, '#reset-password', 'Another-Horse-7-Staple');
    type(element, '#reset-confirm', 'Another-Horse-7-Staple');
    element.querySelector('form')!.dispatchEvent(new Event('submit'));
    fixture.detectChanges();
    expect(element.textContent).toContain('invalid or has expired');
    expect(element.querySelector('a[href="/forgot-password"]')).not.toBeNull();
  });

  it('reset password: a link without a token is refused at once', () => {
    setup(null, { confirmPasswordReset: vi.fn() });
    const fixture = TestBed.createComponent(ResetPasswordPage);
    fixture.detectChanges();
    expect((fixture.nativeElement as HTMLElement).querySelector('form')).toBeNull();
  });

  it('verify email: confirms with the token and says so', () => {
    const verifyEmail = vi.fn(() => of(undefined));
    const { navigate } = setup('tok-456', { verifyEmail });
    const fixture = TestBed.createComponent(VerifyEmailPage);
    fixture.detectChanges();
    expect(verifyEmail).toHaveBeenCalledWith('tok-456');
    expect(navigate).toHaveBeenCalledWith([], { queryParams: {}, replaceUrl: true });
    expect((fixture.nativeElement as HTMLElement).textContent).toContain('Your email is confirmed.');
  });

  it('verify email: an old link explains what to do', () => {
    const expired = new ApiError({ status: 400, code: 'verify_token_invalid', message: 'Invalid.' });
    setup('old', { verifyEmail: vi.fn(() => throwError(() => expired)) });
    const fixture = TestBed.createComponent(VerifyEmailPage);
    fixture.detectChanges();
    expect((fixture.nativeElement as HTMLElement).textContent).toContain('older than 48 hours');
  });
});
