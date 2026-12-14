import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  ViewEncapsulation,
  inject,
  signal,
} from '@angular/core';

import { IconComponent } from '../icon/icon';

/**
 * Wraps a password input and adds a button that shows or hides what was typed.
 *
 *   <app-password-toggle>
 *     <input id="login-password" class="input" type="password" ... />
 *   </app-password-toggle>
 */
@Component({
  selector: 'app-password-toggle',
  imports: [IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  encapsulation: ViewEncapsulation.None,
  template: `
    <ng-content />
    <button
      type="button"
      class="password-toggle__button"
      [attr.aria-label]="visible() ? 'Hide password' : 'Show password'"
      [attr.title]="visible() ? 'Hide password' : 'Show password'"
      [attr.aria-pressed]="visible()"
      [attr.aria-controls]="inputId()"
      (click)="toggle()"
    >
      <app-icon [name]="visible() ? 'eye-off' : 'eye'" [size]="18" />
    </button>
  `,
  styles: `
    app-password-toggle {
      position: relative;
      display: block;
    }
    app-password-toggle > input {
      width: 100%;
      padding-right: 2.75rem;
    }
    .password-toggle__button {
      position: absolute;
      top: 50%;
      right: 0.375rem;
      transform: translateY(-50%);
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 2.25rem;
      height: 2.25rem;
      padding: 0;
      border: 0;
      border-radius: var(--radius-sm, 0.5rem);
      background: transparent;
      color: var(--color-muted, #66718b);
      cursor: pointer;
    }
    .password-toggle__button:hover {
      color: var(--color-text, #111a3a);
      background: var(--color-surface-strong, #f1f3fa);
    }
    .password-toggle__button:focus-visible {
      outline: 2px solid var(--color-primary, #5b4bdc);
      outline-offset: 1px;
    }
  `,
})
export class PasswordToggleComponent {
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);

  readonly visible = signal(false);

  inputId(): string | null {
    return this.input()?.id || null;
  }

  toggle(): void {
    const input = this.input();
    if (!input) {
      return;
    }
    const show = !this.visible();
    const caret = input.selectionStart;
    input.type = show ? 'text' : 'password';
    this.visible.set(show);
    input.focus();
    if (caret !== null) {
      input.setSelectionRange(caret, caret);
    }
  }

  private input(): HTMLInputElement | null {
    return this.host.nativeElement.querySelector('input');
  }
}
