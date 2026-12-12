document.addEventListener('DOMContentLoaded', function () {
    const menuButton = document.getElementById('mobileMenuButton');
    const mobileMenu = document.getElementById('mobileMenu');

    if (!menuButton || !mobileMenu) return;

    let closeTimer;

    const reducedMotion = window.matchMedia(
        '(prefers-reduced-motion: reduce)'
    );

    function isMenuOpen() {
        return menuButton.getAttribute('aria-expanded') === 'true';
    }

    function openMenu() {
        clearTimeout(closeTimer);

        mobileMenu.classList.remove('hidden', 'ph-menu-closing');
        mobileMenu.removeAttribute('inert');

        menuButton.setAttribute('aria-expanded', 'true');
        menuButton.setAttribute('aria-label', 'Close navigation menu');
    }

    function closeMenu() {
        clearTimeout(closeTimer);

        menuButton.setAttribute('aria-expanded', 'false');
        menuButton.setAttribute('aria-label', 'Open navigation menu');

        mobileMenu.setAttribute('inert', '');

        if (reducedMotion.matches) {
            mobileMenu.classList.add('hidden');
            mobileMenu.classList.remove('ph-menu-closing');
            return;
        }

        mobileMenu.classList.add('ph-menu-closing');

        closeTimer = setTimeout(function () {
            mobileMenu.classList.add('hidden');
            mobileMenu.classList.remove('ph-menu-closing');
        }, 200);
    }

    menuButton.addEventListener('click', function () {
        if (isMenuOpen()) {
            closeMenu();
        } else {
            openMenu();
        }
    });

    // Close when clicking outside the menu
    document.addEventListener('click', function (event) {
        if (
            isMenuOpen() &&
            !mobileMenu.contains(event.target) &&
            !menuButton.contains(event.target)
        ) {
            closeMenu();
        }
    });

    // Close after selecting a navigation link
    mobileMenu.querySelectorAll('a').forEach(function (link) {
        link.addEventListener('click', closeMenu);
    });

    // Close using Escape key
    document.addEventListener('keydown', function (event) {
        if (event.key === 'Escape' && isMenuOpen()) {
            menuButton.focus();
            closeMenu();
        }
    });

    // Reset menu when switching to desktop
    window.matchMedia('(min-width: 1200px)')
        .addEventListener('change', function (event) {
            if (event.matches && isMenuOpen()) {
                closeMenu();
            }
        });
});