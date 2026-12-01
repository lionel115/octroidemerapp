// Réglage de l'adresse de l'API dans l'application mobile.
// Chargé avant le script du site : il fixe window.OCTROI_API, puis ajoute un bouton « Serveur ».
(function () {
  var CLE = 'octroi_api';
  var adresse = '';
  try { adresse = localStorage.getItem(CLE) || ''; } catch (e) {}
  window.OCTROI_API = adresse;

  function nettoyer(v) {
    v = (v || '').trim().replace(/\/+$/, '');
    if (v && !/^https?:\/\//i.test(v)) v = 'http://' + v;
    return v;
  }

  function fenetre(premiere) {
    var fond = document.createElement('div');
    fond.className = 'reglage-fond';
    fond.innerHTML =
      '<div class="reglage" role="dialog" aria-modal="true" aria-labelledby="reglage-titre">' +
      '<h2 id="reglage-titre" class="titre">Adresse du serveur</h2>' +
      '<p>' + (premiere
        ? 'L’application a besoin de l’API du projet. Lancez-la sur un ordinateur du même Wi-Fi, puis entrez son adresse.'
        : 'Adresse de l’API utilisée par l’application.') + '</p>' +
      '<label for="reglage-url">Adresse</label>' +
      '<input id="reglage-url" class="mono" inputmode="url" autocomplete="off" placeholder="http://192.168.1.20:8000">' +
      '<p class="reglage-aide">Sur le PC : <span class="mono">python -m uvicorn api.main:app --host 0.0.0.0</span>, puis <span class="mono">ipconfig</span> pour son adresse IPv4.</p>' +
      '<div class="reglage-msg" role="alert"></div>' +
      '<div class="reglage-actions">' + (premiere ? '' : '<button type="button" class="lien" data-r="annuler">Annuler</button>') +
      '<button type="button" class="btn" data-r="tester">Tester et enregistrer</button></div></div>';
    document.body.appendChild(fond);
    var champ = fond.querySelector('#reglage-url');
    var msg = fond.querySelector('.reglage-msg');
    champ.value = adresse;
    champ.focus();

    fond.addEventListener('click', function (e) {
      var r = e.target.getAttribute('data-r');
      if (r === 'annuler') fond.remove();
      if (r !== 'tester') return;
      var v = nettoyer(champ.value);
      if (!v) { msg.textContent = 'Entrez une adresse, par exemple http://192.168.1.20:8000'; return; }
      msg.textContent = 'Test de la connexion…';
      var ctrl = new AbortController();
      var minuteur = setTimeout(function () { ctrl.abort(); }, 6000);
      fetch(v + '/categories', { signal: ctrl.signal })
        .then(function (rep) { if (!rep.ok) throw new Error(); return rep.json(); })
        .then(function () {
          clearTimeout(minuteur);
          try { localStorage.setItem(CLE, v); } catch (e) {}
          location.reload();
        })
        .catch(function () {
          clearTimeout(minuteur);
          msg.textContent = 'Pas de réponse de ' + v + '. Vérifiez que l’API tourne, que le téléphone est sur le même Wi-Fi et que le pare-feu laisse passer le port.';
        });
    });
  }

  document.addEventListener('DOMContentLoaded', function () {
    var style = document.createElement('style');
    style.textContent =
      '.reglage-fond{position:fixed;inset:0;background:rgba(42,26,16,.55);display:flex;align-items:center;justify-content:center;padding:16px;z-index:50}' +
      '.reglage{background:var(--papier);border:2px solid var(--encre);border-radius:14px;box-shadow:var(--ombre);padding:22px;max-width:460px;width:100%}' +
      '.reglage h2{margin:0 0 8px;font-size:22px}.reglage p{margin:0 0 14px;font-size:15px}' +
      '.reglage-aide{color:var(--encre-douce);font-size:13px!important;margin-top:10px!important}' +
      '.reglage-msg{font-size:14px;font-weight:500;color:var(--rouge-fonce);min-height:20px;margin:6px 0 12px}' +
      '.reglage-actions{display:flex;justify-content:flex-end;gap:16px;align-items:center}' +
      '.bouton-serveur{font:inherit;font-size:13px;font-weight:700;background:none;border:2px solid var(--encre);border-radius:99px;padding:4px 12px;color:var(--encre)}';
    document.head.appendChild(style);

    var zone = document.querySelector('.top-droite');
    if (zone) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'bouton-serveur';
      b.textContent = 'Serveur';
      b.title = adresse || 'Aucun serveur réglé';
      b.addEventListener('click', function () { fenetre(false); });
      zone.insertBefore(b, zone.firstChild);
    }
    if (!adresse) fenetre(true);
  });

  // Bouton retour d'Android : ferme la fenêtre de réglage, sinon revient au formulaire,
  // sinon quitte l'application (la page est mémorisée pour la prochaine ouverture).
  // Barre d'état : bleu ciel (texte sombre) pendant l'écran de lancement, puis marron (texte clair) comme le site.
  function barreSite() {
    if (!window.StatusBar) return;
    StatusBar.backgroundColorByHexString('#2A1A10');
    StatusBar.styleLightContent();
  }
  window.addEventListener('kaz:lancement-fini', barreSite);

  document.addEventListener('deviceready', function () {
    if (window.StatusBar) {
      if (document.getElementById('lancement')) {
        StatusBar.backgroundColorByHexString('#7FD3EE');
        StatusBar.styleDefault();
      } else barreSite();
    }
    document.addEventListener('backbutton', function (e) {
      e.preventDefault();
      var fond = document.querySelector('.reglage-fond');
      if (fond) { if (fond.querySelector('[data-r="annuler"]')) fond.remove(); return; }
      if (document.body.classList.contains('page2') && window.kazRetour) return window.kazRetour();
      if (navigator.app && navigator.app.exitApp) navigator.app.exitApp();
    }, false);
  });
})();
