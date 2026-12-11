import { DatePipe } from '@angular/common';
import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { Component, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { FirebaseError, FirebaseOptions, initializeApp } from 'firebase/app';
import {
  Auth,
  GoogleAuthProvider,
  createUserWithEmailAndPassword,
  initializeAuth,
  inMemoryPersistence,
  browserPopupRedirectResolver,
  sendEmailVerification,
  sendPasswordResetEmail,
  signInWithEmailAndPassword,
  signInWithPopup,
  signOut,
} from 'firebase/auth';
import { firstValueFrom } from 'rxjs';
import { Home } from './home';

interface Account {
  email: string;
  emailVerified: boolean;
  isSuperuser: boolean;
  username: string;
  phone: string;
  onboardingComplete: boolean;
  usernameChangesRemaining: number;
  phoneChangesRemaining: number;
  phoneChangesResetAt: string | null;
}

interface Session {
  account: Account | null;
}

@Component({
  selector: 'app-root',
  imports: [DatePipe, FormsModule, Home],
  templateUrl: './app.html',
})
export class App implements OnInit {
  private readonly http = inject(HttpClient);
  private firebase?: Auth;
  protected readonly account = signal<Account | null>(null);
  protected readonly loading = signal(true);
  protected readonly busy = signal(false);
  protected readonly ready = signal(false);
  protected readonly adminUrl = signal('/admin/');
  protected readonly showAccountPage = new URLSearchParams(window.location.search).get('view') === 'account';
  protected readonly message = signal('');
  protected readonly error = signal('');
  protected mode: 'signin' | 'signup' | 'reset' = 'signin';
  protected email = '';
  protected password = '';
  protected verificationPassword = '';
  protected readonly verifying = signal(false);
  protected readonly editing = signal<'username' | 'phone' | null>(null);
  protected username = '';
  protected phone = '';

  async ngOnInit() {
    this.http.get<{ adminUrl: string }>('/runtime-config.json').subscribe({
      next: ({ adminUrl }) => this.adminUrl.set(adminUrl),
      error: () => this.adminUrl.set('/admin/'),
    });
    try {
      const { account } = await firstValueFrom(this.http.get<Session>('/api/auth/session/'));
      this.showAccount(account);
      this.ready.set(true);
    } catch {
      this.error.set('Could not load your session. Refresh the page to try again.');
    } finally {
      this.loading.set(false);
    }
  }

  protected changeMode(mode: typeof this.mode) {
    this.mode = mode;
    this.password = '';
    this.error.set('');
    this.message.set('');
  }

  protected authenticate(method: 'email' | 'google') {
    return this.run(async () => {
      const firebase = await this.getFirebase();
      if (method === 'email' && this.mode === 'reset') {
        try {
          await sendPasswordResetEmail(firebase, this.email.trim());
        } catch (error) {
          if (!(error instanceof FirebaseError) || error.code !== 'auth/user-not-found') throw error;
        }
        this.message.set('If an account can be reset for this address, you’ll receive an email.');
        return;
      }

      try {
        const isSignup = method === 'email' && this.mode === 'signup';
        const credential = method === 'google'
          ? await signInWithPopup(firebase, new GoogleAuthProvider())
          : await (isSignup ? createUserWithEmailAndPassword : signInWithEmailAndPassword)(
            firebase, this.email.trim(), this.password,
          );
        this.password = '';
        if (isSignup) {
          try {
            await sendEmailVerification(credential.user);
            this.message.set('Check your inbox for a link to confirm your email address.');
          } catch {
            this.message.set('Your account was created, but the confirmation email could not be sent.');
          }
        }
        const idToken = await credential.user.getIdToken();
        const { account } = await firstValueFrom(
          this.http.post<Session>('/api/auth/session/', { idToken }),
        );
        this.showAccount(account);
      } finally {
        if (firebase.currentUser) await signOut(firebase);
      }
    });
  }

  protected toggleVerification() {
    this.verifying.update((open) => !open);
    this.verificationPassword = '';
  }

  protected verifyEmail() {
    const account = this.account();
    if (!account || !this.verificationPassword) return;

    return this.run(async () => {
      const firebase = await this.getFirebase();
      try {
        const { user } = await signInWithEmailAndPassword(
          firebase, account.email, this.verificationPassword,
        );
        if (user.emailVerified) {
          const idToken = await user.getIdToken(true);
          const session = await firstValueFrom(
            this.http.post<Session>('/api/auth/session/', { idToken }),
          );
          this.account.set(session.account);
          this.message.set('Your email address is confirmed.');
        } else {
          await sendEmailVerification(user);
          this.message.set('Check your inbox for a link to confirm your email address. Return here and select Verify email again after opening it.');
        }
        this.toggleVerification();
      } finally {
        this.verificationPassword = '';
        if (firebase.currentUser) await signOut(firebase);
      }
    });
  }

  protected editField(field: 'username' | 'phone') {
    this.editing.set(field);
  }

  protected submitProfile() {
    if (!this.account()?.onboardingComplete) return this.saveProfile();

    const field = this.editing();
    if (field && this[field].trim() !== this.account()?.[field]) return this.saveField(field);
    return;
  }

  private saveField(field: 'username' | 'phone') {
    return this.run(async () => {
      const { account } = await firstValueFrom(
        this.http.patch<Session>('/api/profile/', { [field]: this[field] }),
      );
      this.showAccount(account);
      this.message.set(field === 'username' ? 'Username saved.' : 'Phone number saved.');
    });
  }

  protected saveProfile(skip = false) {
    return this.run(async () => {
      const update = skip
        ? { onboardingComplete: true }
        : { username: this.username, phone: this.phone, onboardingComplete: true };
      const { account } = await firstValueFrom(this.http.patch<Session>('/api/profile/', update));
      this.showAccount(account);
      if (!skip) this.message.set('Profile saved.');
    });
  }

  protected logOut() {
    return this.run(async () => {
      await firstValueFrom(this.http.delete<Session>('/api/auth/session/'));
      this.showAccount(null);
      this.changeMode('signin');
    });
  }

  private async getFirebase() {
    if (!this.firebase) {
      let config: FirebaseOptions;
      try {
        config = await firstValueFrom(this.http.get<FirebaseOptions>('/firebase-config.json'));
      } catch {
        throw new Error('Sign-in is awaiting Firebase configuration.');
      }
      this.firebase = initializeAuth(initializeApp(config), {
        persistence: inMemoryPersistence,
        popupRedirectResolver: browserPopupRedirectResolver,
      });
    }
    return this.firebase;
  }

  private showAccount(account: Account | null) {
    this.account.set(account);
    this.editing.set(null);
    this.verifying.set(false);
    this.verificationPassword = '';
    this.username = account?.username ?? '';
    this.phone = account?.phone ?? '';
  }

  private async run(action: () => Promise<void>) {
    if (this.busy()) return;
    this.busy.set(true);
    this.error.set('');
    this.message.set('');
    try {
      await action();
    } catch (error) {
      if (error instanceof HttpErrorResponse) {
        this.error.set(error.error?.error ?? 'The service is unavailable. Try again.');
      } else if (error instanceof FirebaseError) {
        const messages: Record<string, string> = {
          'auth/invalid-credential': 'Check your email and password.',
          'auth/email-already-in-use': 'Try signing in or resetting your password.',
          'auth/weak-password': 'Choose a stronger password.',
          'auth/password-does-not-meet-requirements': 'Choose a stronger password.',
          'auth/popup-closed-by-user': 'The Google sign-in window was closed.',
          'auth/popup-blocked': 'Allow pop-ups for this site and try again.',
          'auth/account-exists-with-different-credential': 'Use the sign-in method you originally used.',
          'auth/too-many-requests': 'Too many attempts. Try again later.',
        };
        this.error.set(messages[error.code] ?? 'Sign-in could not be completed. Try again.');
      } else {
        this.error.set(error instanceof Error ? error.message : 'Something went wrong. Try again.');
      }
    } finally {
      this.busy.set(false);
    }
  }
}
