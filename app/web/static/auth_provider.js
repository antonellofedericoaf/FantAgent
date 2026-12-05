(() => {
  'use strict';
  const authAppearance = {
    variables: {
      colorPrimary: '#b9f34a', colorPrimaryForeground: '#071a32',
      colorBackground: '#ffffff', colorForeground: '#071a32',
      colorInput: '#ffffff', colorInputForeground: '#071a32',
      colorBorder: '#dce7df', colorNeutral: '#071a32',
      colorMuted: '#f1f7f3', colorMutedForeground: '#5f706d',
      colorRing: '#16b9d4', colorDanger: '#b93846',
      fontFamily: 'system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
      fontFamilyButtons: 'inherit', borderRadius: '0.85rem'
    },
    options: {socialButtonsVariant: 'blockButton', socialButtonsPlacement: 'top'},
    elements: {
      rootBox: {width: '100%'},
      cardBox: {width: '100%', maxWidth: '100%', border: '1px solid #dce7df', borderRadius: '20px', boxShadow: '0 18px 48px rgba(7,26,50,0.09)'},
      card: {padding: '28px', boxShadow: 'none', border: 'none', borderRadius: '20px'},
      headerTitle: {fontSize: '25px', fontWeight: '750', letterSpacing: '-0.04em', color: '#071a32'},
      headerSubtitle: {color: '#5f706d', fontSize: '14px', lineHeight: '1.6'},
      formFieldLabel: {color: '#071a32', fontSize: '14px', fontWeight: '650'},
      formFieldInput: {fontSize: '16px', minHeight: '46px', borderRadius: '11px', border: '1px solid #dce7df', boxShadow: 'none'},
      formButtonPrimary: {
        background: '#b9f34a', backgroundImage: 'none', color: '#071a32',
        minHeight: '48px', border: '1px solid #b9f34a', borderRadius: '12px',
        boxShadow: 'none', fontSize: '15px', fontWeight: '750',
        '&:hover': {background: '#cbff63', backgroundImage: 'none', color: '#071a32'},
        '&:focus-visible': {outline: '3px solid rgba(22,185,212,0.4)', outlineOffset: '3px'}
      },
      socialButtons: {gridTemplateColumns: '1fr', gap: '10px'},
      socialButtonsBlockButton: {width: '100%', minHeight: '46px', borderRadius: '11px', background: '#ffffff', border: '1px solid #dce7df', boxShadow: 'none', '&:hover': {background: '#f0f9f5', borderColor: '#16b9d4'}},
      socialButtonsBlockButtonText: {color: '#071a32', fontWeight: '650', fontSize: '14px'},
      dividerLine: {background: '#dce7df'}, dividerText: {color: '#5f706d'},
      footer: {background: '#f1f7f3', backgroundImage: 'none', borderTop: '1px solid #e2ebe5'},
      footerActionText: {color: '#5f706d'},
      footerActionLink: {color: '#087d91', fontWeight: '700'},
      formFieldAction: {color: '#087d91', fontWeight: '650'},
      formResendCodeLink: {color: '#087d91'},
      identityPreviewEditButton: {color: '#087d91'},
      formFieldInputShowPasswordButton: {color: '#5f706d'}
    }
  };
  const nativeFetch = window.fetch.bind(window);
  const publicPaths = new Set(['/api/auth/config', '/api/health', '/api/plans', '/api/access']);
  const loadScript = (src, publishableKey) => new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.src = src; script.async = true; script.crossOrigin = 'anonymous';
    if (publishableKey) script.dataset.clerkPublishableKey = publishableKey;
    const timeout=setTimeout(()=>reject(new Error('Servizio di accesso non disponibile. Riprova tra poco.')),20000);
    script.onload = () => {clearTimeout(timeout);resolve();};
    script.onerror = () => {clearTimeout(timeout);reject(new Error('Servizio di accesso non disponibile. Riprova tra poco.'));};
    document.head.appendChild(script);
  });
  const ready = (async () => {
    const response = await nativeFetch('/api/auth/config', {credentials: 'same-origin'});
    if (!response.ok) throw new Error('Configurazione di accesso non disponibile.');
    const config = await response.json();
    if (config.provider === 'local') return {...config, clerk: null};
    if (config.provider !== 'clerk' || !config.configured)
      throw new Error('Accesso social in configurazione. Riprova tra poco.');
    if (!/^[a-z0-9][a-z0-9.-]*[a-z0-9]$/i.test(config.frontend_api))
      throw new Error('Configurazione di accesso non valida.');
    const cdn = 'https://' + config.frontend_api + '/npm/';
    await loadScript(cdn + '@clerk/ui@1/dist/ui.browser.js');
    await loadScript(cdn + '@clerk/clerk-js@6/dist/clerk.browser.js', config.publishable_key);
    const localization = await import('/static/vendor/clerk-localizations/it-IT.mjs')
      .then(({itIT}) => ({
        ...itIT,
        formFieldInputPlaceholder__emailAddress_username: 'Email o nome utente',
        socialButtonsBlockButtonManyInView: 'Continua con {{provider|titleize}}',
        signIn: {...itIT.signIn, start: {...itIT.signIn.start,
          title: 'Accedi a Tattica 90', subtitle: 'Ritrova le tue rose e prepara la prossima giornata.'}},
        signUp: {...itIT.signUp, start: {...itIT.signUp.start,
          subtitle: 'Scegli con i dati di Tattica 90.', subtitleCombined: 'Scegli con i dati di Tattica 90.'}}
      })).catch(() => undefined);
    await window.Clerk.load({
      ui: {ClerkUI: window.__internal_ClerkUICtor}, appearance: authAppearance, localization
    });
    window.dispatchEvent(new CustomEvent('auth:ready'));
    return {...config, clerk: window.Clerk};
  })();
  window.fantagentAuthReady = ready;
  // All existing same-origin API helpers get a fresh Clerk session token.
  window.fetch = async (resource, options) => {
    const url = new URL(resource instanceof Request ? resource.url : resource, location.href);
    if (url.origin !== location.origin || !url.pathname.startsWith('/api/') || publicPaths.has(url.pathname))
      return nativeFetch(resource, options);
    const method = options?.method || (resource instanceof Request ? resource.method : 'GET');
    if (location.pathname === '/app' && !window.Clerk?.session &&
        (method === 'GET' || (method === 'POST' && url.pathname.startsWith('/api/league-simulator/'))))
      return nativeFetch(resource, options);
    const auth = await ready.catch(() => ({clerk:null}));
    if (auth.clerk?.session) {
      const headers = new Headers(options?.headers || (resource instanceof Request ? resource.headers : undefined));
      if (!headers.has('Authorization')) {
        const token = await auth.clerk.session.getToken();
        if (token) headers.set('Authorization', 'Bearer ' + token);
      }
      options = {...options, headers};
    }
    const response = await nativeFetch(resource, options);
    if (auth.clerk && response.status === 409 && location.pathname === '/app') {
      const body = await response.clone().json().catch(() => ({}));
      if (body.detail?.code === 'account_link_required') location.replace('/?link=1');
    }
    return response;
  };
  window.fantagentSignOut = async () => {
    const auth = await ready;
    const response = await nativeFetch('/api/auth/logout', {method: 'POST', credentials: 'same-origin'});
    if (!response.ok) throw new Error('Uscita non riuscita. Riprova.');
    if (auth.clerk) await auth.clerk.signOut({redirectUrl: location.origin + '/'});
  };
  // Consumers display the error in their own view; avoid an unhandled rejection on public pages.
  ready.catch(() => {});
})();
