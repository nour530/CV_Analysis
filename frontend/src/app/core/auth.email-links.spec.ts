import { vi } from 'vitest';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { API_BASE_URL } from './api.config';
import { AuthService } from './auth.service';

const BASE_URL = 'http://api.test';

describe('AuthService email links', () => {
  let service: AuthService;
  let httpMock: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: API_BASE_URL, useValue: BASE_URL },
      ],
    });
    service = TestBed.inject(AuthService);
    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => httpMock.verify());

  it('asks for a reset link and returns the server message', () => {
    let message = '';
    service.requestPasswordReset('a@example.com').subscribe((m) => (message = m));
    const request = httpMock.expectOne(`${BASE_URL}/api/v1/auth/password-reset/request`);
    expect(request.request.body).toEqual({ email: 'a@example.com' });
    request.flush({ message: 'If an account uses this address, a link is on its way.' }, { status: 202, statusText: 'Accepted' });
    expect(message).toContain('link is on its way');
  });

  it('sets the new password with the token, then clears the local session', () => {
    const clear = vi.spyOn(service, 'clearSession');
    let done = false;
    service.confirmPasswordReset('tok-123', 'Another-Horse-7-Staple').subscribe(() => (done = true));
    const request = httpMock.expectOne(`${BASE_URL}/api/v1/auth/password-reset/confirm`);
    expect(request.request.body).toEqual({ token: 'tok-123', new_password: 'Another-Horse-7-Staple' });
    request.flush(null, { status: 204, statusText: 'No Content' });
    expect(done).toBe(true);
    expect(clear).toHaveBeenCalled();
  });

  it('reports an invalid reset link by its code', () => {
    let code = '';
    service.confirmPasswordReset('old', 'Another-Horse-7-Staple').subscribe({ error: (e) => (code = e.code) });
    httpMock
      .expectOne(`${BASE_URL}/api/v1/auth/password-reset/confirm`)
      .flush({ error: { code: 'reset_token_invalid', message: 'This reset link is invalid.' } }, { status: 400, statusText: 'Bad Request' });
    expect(code).toBe('reset_token_invalid');
  });

  it('confirms the email with the token', () => {
    let done = false;
    service.verifyEmail('tok-456').subscribe(() => (done = true));
    const request = httpMock.expectOne(`${BASE_URL}/api/v1/auth/verify-email`);
    expect(request.request.body).toEqual({ token: 'tok-456' });
    request.flush(null, { status: 204, statusText: 'No Content' });
    expect(done).toBe(true);
  });
});
