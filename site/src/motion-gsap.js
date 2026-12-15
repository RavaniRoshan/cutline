/*
 * Cutline GSAP + ScrollTrigger site-wide choreography and parallax engine.
 * Compositor-only transforms and opacity, prefers-reduced-motion safe,
 * and zero-hidden-element guarantee above the fold or without JS.
 */
(() => {
  const MOTION_CONFIG = {
    heroEase: "power3.out",
    revealEase: "power3.out",
    panelEase: "power2.out",
    heroDuration: 0.72,
    revealDuration: 0.64,
    panelDuration: 0.26,
    parallaxScrub: 0.85,
    heroCanvasParallaxY: 12,
    heroStageParallaxY: -22,
    graphGridShiftPx: 68,
    artParallaxPct: 5,
  };

  function shouldAnimateReveal(topPx, viewportHeight) {
    /* Only animate scroll reveals for elements positioned near/below the initial fold */
    return topPx > viewportHeight * 0.92;
  }

  function computeScrollPhase(progress) {
    const p = progress < 0 ? 0 : progress > 1 ? 1 : progress;
    return Number((p * 2.4).toFixed(3));
  }

  if (typeof globalThis !== "undefined") {
    globalThis.CutlineMotionConfig = {
      ...MOTION_CONFIG,
      shouldAnimateReveal,
      computeScrollPhase,
    };
  }

  if (typeof window === "undefined" || typeof document === "undefined") {
    return;
  }

  const init = () => {
    const gsap = window.gsap;
    const ScrollTrigger = window.ScrollTrigger;
    if (!gsap || !ScrollTrigger) return;

    gsap.registerPlugin(ScrollTrigger);
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const animatePanel = (el) => {
      if (!el || reduced) return;
      gsap.fromTo(
        el,
        { opacity: 0, y: 10 },
        {
          opacity: 1,
          y: 0,
          duration: MOTION_CONFIG.panelDuration,
          ease: MOTION_CONFIG.panelEase,
          clearProps: "transform,opacity",
          overwrite: "auto",
        }
      );
    };

    window.CutlineMotion = {
      ready: true,
      gsapVersion: gsap.version || "3",
      reduced,
      animatePanel,
    };
    document.documentElement.dataset.gsapReady = "true";

    const mm = gsap.matchMedia();

    mm.add("(prefers-reduced-motion: no-preference)", () => {
      /* 1. Sleek top scroll-progress hairline ------------------------------- */
      const progressBar = document.getElementById("scroll-progress-bar");
      if (progressBar) {
        gsap.set(progressBar, { scaleX: 0, transformOrigin: "left center" });
        gsap.to(progressBar, {
          scaleX: 1,
          ease: "none",
          scrollTrigger: {
            trigger: document.documentElement,
            start: "top top",
            end: "bottom bottom",
            scrub: 0.15,
          },
        });
      }

      /* 2. Page entrance choreography (Hero & Interior Page Heroes) --------- */
      const heroCopyItems = gsap.utils.toArray(
        ".hero-masthead-left > .eyebrow, .hero-masthead-left > h1, .hero-masthead-right > .hero-lede, .hero-masthead-right > .hero-actions, .hero-masthead-right > .hero-direction-bar"
      );
      if (heroCopyItems.length) {
        gsap.from(heroCopyItems, {
          y: 18,
          opacity: 0,
          duration: MOTION_CONFIG.heroDuration,
          stagger: 0.055,
          ease: MOTION_CONFIG.heroEase,
          clearProps: "transform,opacity",
        });
      }

      const proofStage = document.querySelector(".workbench-shell");
      if (proofStage) {
        gsap.from(proofStage, {
          y: 26,
          scale: 0.988,
          opacity: 0,
          duration: 0.78,
          delay: 0.12,
          ease: MOTION_CONFIG.heroEase,
          clearProps: "transform,opacity",
        });
      }

      const pageHeroItems = gsap.utils.toArray(
        ".page-hero .eyebrow, .page-hero h1, .page-hero .hero-lede, .page-hero .docs-search-bar, .page-hero .docs-quick-pills, .page-hero .page-hero-actions, .page-hero .study-palette, .page-hero .gallery-stats-box, .page-hero .study-meta-card, .page-hero .docs-article-meta"
      );
      if (pageHeroItems.length) {
        gsap.from(pageHeroItems, {
          y: 16,
          opacity: 0,
          duration: 0.62,
          stagger: 0.055,
          ease: MOTION_CONFIG.heroEase,
          clearProps: "transform,opacity",
        });
      }

      /* 3. Hero dot-field shader, grid & proof-stage depth parallax ----------- */
      document.querySelectorAll("canvas[data-dot-shader], canvas[data-ascii-shader]").forEach((canvas) => {
        const host = canvas.closest("section") || canvas.parentElement;
        if (!host) return;
        gsap.to(canvas, {
          yPercent: MOTION_CONFIG.heroCanvasParallaxY,
          opacity: 0.65,
          ease: "none",
          scrollTrigger: {
            trigger: host,
            start: "top top",
            end: "bottom top",
            scrub: MOTION_CONFIG.parallaxScrub,
            onUpdate: (self) => {
              canvas.dataset.scrollPhase = String(computeScrollPhase(self.progress));
            },
          },
        });
      });

      const stageWrap = document.querySelector(".workbench-shell");
      if (stageWrap && window.innerWidth >= 1080) {
        gsap.to(stageWrap, {
          y: MOTION_CONFIG.heroStageParallaxY,
          ease: "none",
          scrollTrigger: {
            trigger: ".hero-obsidian-stage",
            start: "top bottom",
            end: "bottom top",
            scrub: MOTION_CONFIG.parallaxScrub,
          },
        });
      }

      /* 4. Architectural 20px graph-paper background parallax --------------- */
      gsap.utils.toArray(".graph-canvas").forEach((band) => {
        gsap.fromTo(
          band,
          { backgroundPositionY: "0px" },
          {
            backgroundPositionY: `${MOTION_CONFIG.graphGridShiftPx}px`,
            ease: "none",
            scrollTrigger: {
              trigger: band,
              start: "top bottom",
              end: "bottom top",
              scrub: 1.1,
            },
          }
        );
      });

      /* 5. Inner artwork gentle optical parallax ---------------------------- */
      gsap.utils.toArray(".card-art svg, .study-art svg, .mini-study-art svg").forEach((svg) => {
        const frame = svg.parentElement;
        if (!frame) return;
        gsap.fromTo(
          svg,
          { yPercent: -MOTION_CONFIG.artParallaxPct },
          {
            yPercent: MOTION_CONFIG.artParallaxPct,
            ease: "none",
            scrollTrigger: {
              trigger: frame,
              start: "top bottom",
              end: "bottom top",
              scrub: 0.9,
            },
          }
        );
      });

      /* 6. Monumental footer wordmark parallax emergence -------------------- */
      const footerWordmark = document.querySelector(".footer-monument-svg");
      if (footerWordmark) {
        gsap.fromTo(
          footerWordmark,
          { y: 28, opacity: 0.55 },
          {
            y: 0,
            opacity: 1,
            ease: "none",
            scrollTrigger: {
              trigger: ".site-footer",
              start: "top 95%",
              end: "bottom bottom",
              scrub: 0.65,
            },
          }
        );
      }

      /* 7. Staggered ScrollTrigger.batch reveals for below-fold sections ---- */
      const revealSelector = [
        ".split-band-head",
        ".role-card",
        ".bento-card",
        ".proof-quote-bar",
        ".setup-stage-card",
        ".dial-cta-card",
        ".frontier-head",
        ".frontier-card",
        ".sticky-rail",
        ".studio-frame",
        ".metric-card",
        ".mechanism-hero-card",
        ".mechanism-card",
        ".direction-card",
        ".token-card",
        ".map-card",
        ".compare-frame",
        ".study-card",
        ".doc-index-card",
        ".motion-scene",
        ".motion-invariant-card",
        ".doc-pager-card",
        ".closing-statement",
      ].join(", ");

      const vh = window.innerHeight || 900;
      const belowFoldTargets = gsap.utils
        .toArray(revealSelector)
        .filter((el) => shouldAnimateReveal(el.getBoundingClientRect().top, vh));

      if (belowFoldTargets.length) {
        gsap.set(belowFoldTargets, { y: 22, opacity: 0 });
        ScrollTrigger.batch(belowFoldTargets, {
          start: "top 92%",
          once: true,
          onEnter: (batch) => {
            gsap.to(batch, {
              y: 0,
              opacity: 1,
              duration: MOTION_CONFIG.revealDuration,
              stagger: 0.065,
              ease: MOTION_CONFIG.revealEase,
              clearProps: "transform,opacity",
              overwrite: "auto",
            });
          },
        });
      }

      /* 8. Tactile hover micro-lift on showcase cards ----------------------- */
      gsap.utils.toArray(".role-card, .bento-card, .frontier-card, .direction-card, .study-card, .doc-index-card").forEach((card) => {
        card.addEventListener("pointerenter", () => {
          gsap.to(card, { y: -3, duration: 0.22, ease: "power2.out", overwrite: "auto" });
        });
        card.addEventListener("pointerleave", () => {
          gsap.to(card, { y: 0, duration: 0.28, ease: "power2.out", overwrite: "auto" });
        });
      });

      /* 9. Smooth anchor navigation ----------------------------------------- */
      document.querySelectorAll('a[href^="#"]').forEach((anchor) => {
        const id = (anchor.getAttribute("href") || "").slice(1);
        if (!id) return;
        anchor.addEventListener("click", (event) => {
          const target = document.getElementById(id);
          if (!target) return;
          event.preventDefault();
          const top = target.getBoundingClientRect().top + window.scrollY - 82;
          window.scrollTo({ top: Math.max(0, top), behavior: "smooth" });
          history.replaceState(null, "", `#${id}`);
        });
      });

      return () => {
        ScrollTrigger.getAll().forEach((st) => st.kill());
      };
    });
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init, { once: true });
  } else {
    init();
  }
})();
