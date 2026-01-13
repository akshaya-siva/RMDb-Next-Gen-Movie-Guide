import streamlit as st
import pandas as pd
import requests
import pickle
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
import time
import difflib
from datetime import datetime, timedelta
# --- UI Config ---
st.set_page_config(page_title="RMDb: Global Movie Expert", layout="wide", page_icon="🎬")
# --- Custom CSS ---
st.markdown("""
    <style>
    /* Global Styling */
    .stApp { background-color: #0e1117; color: #ffffff; }
    
    /* Horizontal Scroll Logic - TARGET ONLY BROAD ROWS (5+ columns) */
    /* This prevents breaking the 2-column Discover results cards */
    div[data-testid="stHorizontalBlock"]:has(div[data-testid="stColumn"]:nth-child(5)) {
        flex-wrap: nowrap !important;
        overflow-x: auto !important;
        overflow-y: hidden !important;
        white-space: nowrap !important;
        padding-bottom: 15px !important;
        gap: 15px !important;
    }
    
    /* Force column items to stay fixed width only inside scrollable rows */
    div[data-testid="stHorizontalBlock"]:has(div[data-testid="stColumn"]:nth-child(5)) [data-testid="stColumn"] {
        flex: 0 0 auto !important; 
        min-width: 230px !important;
        width: 230px !important;
    }
    
    /* Custom Scrollbar */
    ::-webkit-scrollbar { height: 8px; }
    ::-webkit-scrollbar-track { background: #0e1117; }
    ::-webkit-scrollbar-thumb { background: #333; border-radius: 4px; }
    ::-webkit-scrollbar-thumb:hover { background: #E50914; }
    
    /* Movie Card Styling (Used in Discover Results) */
    .movie-card {
        background: rgba(255, 255, 255, 0.05);
        border-radius: 10px;
        padding: 15px;
        transition: transform 0.2s;
        border: 1px solid rgba(255, 255, 255, 0.1);
        margin-bottom: 20px;
    }
    .movie-card:hover { transform: scale(1.01); border-color: #E50914; }
    
    .movie-title { 
        font-size: 16px; 
        font-weight: bold; 
        height: 48px; 
        line-height: 24px;
        color: #E50914; 
        display: -webkit-box; 
        -webkit-line-clamp: 2; 
        -webkit-box-orient: vertical; 
        overflow: hidden; 
        margin-bottom: 2px; 
        white-space: normal; 
    }
    .meta-text { 
        font-size: 13px; 
        color: #cccccc; 
        height: 20px;
        margin-bottom: 5px; 
        display: flex;
        align-items: center;
        gap: 5px;
    }
    
    /* OTT Icons and placeholders */
    .ott-container { 
        display: flex; 
        gap: 8px; 
        height: 35px; 
        align-items: center; 
        margin-bottom: 10px;
    }
    .ott-icon { width: 30px; height: 30px; border-radius: 4px; transition: 0.2s; cursor: pointer; }
    .ott-icon:hover { transform: scale(1.1); border: 1px solid #E50914; }
    
    /* Section Headers */
    .section-header { font-size: 24px; font-weight: bold; margin-top: 30px; margin-bottom: 15px; border-left: 5px solid #E50914; padding-left: 10px; }
    
    /* Overview Expander Styling */
    .stExpander {
        background: transparent !important;
        border: 1px solid rgba(255,255,255,0.1) !important;
        border-radius: 4px !important;
        margin-top: 10px !important;
    }
    .overview-text {
        font-size: 13px;
        color: #cccccc;
        white-space: normal;
        margin-bottom: 10px;
    }
    .trailer-btn {
        display: block;
        text-align: center;
        background: #1f1f1f;
        color: white !important;
        padding: 8px;
        border-radius: 4px;
        text-decoration: none;
        font-size: 13px;
        font-weight: 600;
        border: 1px solid #333;
    }
    .trailer-btn:hover { background: #333; }
    
    div[data-testid="stExpander"] div[role="group"] {
        white-space: normal !important;
    }
    
    /* Smart Explanation Badge */
    .smart-badge { 
        background: rgba(229, 9, 20, 0.1); 
        color: #E50914; 
        font-size: 11px; 
        padding: 2px 6px; 
        border: 1px solid #E50914; 
        border-radius: 4px; 
        margin-top: 5px;
        display: inline-block;
    }
    
    /* Taste DNA Styling */
    .dna-card {
        background: rgba(255, 255, 255, 0.03);
        border: 1px solid rgba(255, 255, 255, 0.05);
        border-radius: 12px;
        padding: 20px;
        margin-top: 20px;
    }
    .dna-item { margin-bottom: 15px; }
    .dna-label { 
        font-size: 14px; 
        font-weight: 600; 
        text-transform: uppercase; 
        letter-spacing: 1px;
        color: #cccccc;
        margin-bottom: 6px; 
        display: flex; 
        justify-content: space-between; 
    }
    .dna-percent { color: #E50914; font-weight: bold; }
    .archetype-title { font-size: 22px; font-weight: bold; color: #E50914; margin-bottom: 5px; }
    </style>
""", unsafe_allow_html=True)
# --- Session State ---
if 'watchlist' not in st.session_state: st.session_state.watchlist = []
if 'last_recs' not in st.session_state: st.session_state.last_recs = None
if 'last_stars' not in st.session_state: st.session_state.last_stars = None
API_KEY = '7b995d3c6fd91a2284b4ad8cb390c7b8'
NO_POSTER = "https://via.placeholder.com/500x750?text=Poster+Not+Available"
# --- Mood Mapping ---
MOODS = {
    "Select a Mood": [],
    "Adrenaline Rush": ["Action", "Adventure", "Thriller", "Crime"],
    "Laugh Out Loud": ["Comedy", "Family", "Animation"],
    "Cry / Emotional": ["Drama", "Romance"],
    "Mind Bending": ["Science Fiction", "Mystery", "Thriller"],
    "Spooky Vibes": ["Horror", "Thriller"],
    "Inspirational": ["Documentary", "History", "Drama"]
}
# --- Helper Functions ---
def handle_watchlist(title):
    if title not in st.session_state.watchlist:
        st.session_state.watchlist.append(title)
        st.toast(f"✅ '{title}' saved to Watchlist")
    else:
        st.toast(f"ℹ️ '{title}' is already in Watchlist")
@st.cache_resource
def load_data():
    try:
        with open('movie_metadata.pkl', 'rb') as file:
            return pickle.load(file)
    except FileNotFoundError:
        st.error("❌ 'movie_metadata.pkl' not found. Please run the Jupyter Notebook first to generate the data.")
        st.stop()
data = load_data()
movies, tfidf_matrix, tfidf = data['movies'], data['tfidf_matrix'], data['tfidf_vectorizer']
# --- API Fetchers ---
@st.cache_data(ttl=3600)
def fetch_trending_movies():
    try:
        url = f"https://api.themoviedb.org/3/trending/movie/week?api_key={API_KEY}"
        return requests.get(url).json().get('results', [])[:10]
    except: return []
@st.cache_data(ttl=3600)
def fetch_top_rated():
    try:
        url = f"https://api.themoviedb.org/3/movie/top_rated?api_key={API_KEY}&language=en-US&page=1"
        return requests.get(url).json().get('results', [])[:10]
    except: return []
@st.cache_data(ttl=3600)
def fetch_by_genre(genre_ids):
    try:
        url = f"https://api.themoviedb.org/3/discover/movie?api_key={API_KEY}&with_genres={genre_ids}&sort_by=popularity.desc&page=1"
        return requests.get(url).json().get('results', [])[:10]
    except: return []
@st.cache_data(ttl=3600)
def fetch_hidden_gems():
    try:
        # High rating, decent vote count but not massive (under 3000), sorted by rating
        url = f"https://api.themoviedb.org/3/discover/movie?api_key={API_KEY}&sort_by=vote_average.desc&vote_count.gte=300&vote_count.lte=3000&vote_average.gte=7.5&page=1"
        return requests.get(url).json().get('results', [])[:10]
    except: return []
@st.cache_data(ttl=3600)
def fetch_date_night():
    try:
        # Romance (10749) + Comedy (35)
        url = f"https://api.themoviedb.org/3/discover/movie?api_key={API_KEY}&with_genres=10749,35&sort_by=popularity.desc&page=1"
        return requests.get(url).json().get('results', [])[:10]
    except: return []
# --- NEW FETCHERS ---
@st.cache_data(ttl=3600)
def fetch_books_to_movies():
    try:
        url = f"https://api.themoviedb.org/3/discover/movie?api_key={API_KEY}&with_keywords=818&sort_by=popularity.desc&page=1"
        return requests.get(url).json().get('results', [])[:10]
    except: return []
@st.cache_data(ttl=3600)
def fetch_animation():
    try:
        url = f"https://api.themoviedb.org/3/discover/movie?api_key={API_KEY}&with_genres=16&sort_by=popularity.desc&page=1"
        return requests.get(url).json().get('results', [])[:10]
    except: return []
@st.cache_data(show_spinner=False)
def fetch_movie_details(movie_id, title, country_code):
    try:
        url = f"https://api.themoviedb.org/3/movie/{movie_id}?api_key={API_KEY}&append_to_response=watch/providers,videos"
        res = requests.get(url, timeout=3).json()
        
        poster_path = res.get('poster_path')
        poster = f"https://image.tmdb.org/t/p/w500{poster_path}" if poster_path else NO_POSTER
        overview = res.get('overview', 'No overview available.')
        
        providers = res.get('watch/providers', {}).get('results', {}).get(country_code, {}).get('flatrate', [])[:3] 
        ott_links = []
        for p in providers:
            p_name = p['provider_name']
            logo = f"https://image.tmdb.org/t/p/original{p['logo_path']}"
            query = urllib.parse.quote(title)
            
            if 'Netflix' in p_name: link = f"https://www.netflix.com/search?q={query}"
            elif 'Prime' in p_name: link = f"https://www.primevideo.com/search/ref=atv_sr_filter?phrase={query}"
            elif 'Disney' in p_name or 'Hotstar' in p_name: 
                link = f"https://www.hotstar.com/in/explore?search_query={query}" if country_code == 'IN' else f"https://www.disneyplus.com/search?q={query}"
            else: link = f"https://www.google.com/search?q=watch+{query}+{p_name}"
            
            ott_links.append({'name': p_name, 'logo': logo, 'url': link})
            
        imdb_id = res.get('imdb_id')
        imdb_link = f"https://www.imdb.com/title/{imdb_id}/" if imdb_id else f"https://www.imdb.com/find?q={urllib.parse.quote(title)}"
            
        trailer_key = next((v['key'] for v in res.get('videos', {}).get('results', []) if v['type'] == 'Trailer'), None)
        trailer_url = f"https://www.youtube.com/watch?v={trailer_key}" if trailer_key else f"https://www.youtube.com/results?search_query={title}+trailer"
        
        return {'poster': poster, 'providers': ott_links, 'trailer': trailer_url, 'overview': overview, 'imdb': imdb_link, 'release_date': res.get('release_date', '')}
    except: return {'poster': NO_POSTER, 'providers': [], 'trailer': '#', 'overview': 'N/A', 'imdb': '#', 'release_date': ''}
def display_movie_row(header, movies_list, country_code):
    st.markdown(f"<div class='section-header'>{header}</div>", unsafe_allow_html=True)
    if not movies_list:
        st.warning("No movies found.")
        return
    # Fetch details in parallel for the whole row (10 items)
    with ThreadPoolExecutor() as ex:
        assets = list(ex.map(lambda x: fetch_movie_details(x.get('id') or x.get('movie_id'), x['title'], country_code), movies_list))
    
    # 10 columns for horizontal scroll (User wants to see 5 initially)
    # The CSS ensures each col is min-width 230px, so 5 items ~ 1100px. 
    cols = st.columns(10) 
    
    for idx, m in enumerate(movies_list):
        asset = assets[idx]
        with cols[idx]:
            st.image(asset['poster'], use_container_width=True)
            # Unified Header (Title + Meta + Icons) for perfect alignment
            # Title (48px) + Meta (20px) + Gap (5px) + Icons (35px) = 108px fixed height area
            if asset['providers']:
                status_html = "".join([f'<a href="{p["url"]}" target="_blank"><img src="{p["logo"]}" class="ott-icon" title="{p["name"]}"></a>' for p in asset['providers']])
                opacity = "1"
            else:
                today = datetime.now()
                rel_date_str = asset['release_date']
                status_html = "&nbsp;"
                opacity = "0"
                
                if rel_date_str:
                    try:
                        rel_date = datetime.strptime(rel_date_str, "%Y-%m-%d")
                        if rel_date > today:
                            status_html = f"<span style='font-size:11px; color:#ffcc00; font-weight:bold;'>📅 Releases: {rel_date_str}</span>"
                            opacity = "1"
                        elif today - timedelta(days=120) <= rel_date <= today:
                            status_html = "<span style='font-size:11px; color:#E50914; font-weight:bold;'>🍿 In Theatres</span>"
                            opacity = "1"
                    except: pass
                
                status_html = status_html if status_html else "&nbsp;"
            
            header_html = f"""
            <div class='movie-title'>{m['title']}</div>
            <div class='meta-text'>⭐ {m['vote_average']:.1f} | 📅 {m.get('release_date', '')[:4]}</div>
            <div class='ott-container' style='opacity:{opacity};'>{status_html}</div>
            """
            st.markdown(header_html, unsafe_allow_html=True)
            
            # --- MERGED FEATURE: Overview & Trailer Dropdown ---
            with st.expander("Overview & Trailer"):
                st.markdown(f"<div class='overview-text'>{asset['overview'][:150]}...</div>", unsafe_allow_html=True)
                st.markdown(f'<a href="{asset["trailer"]}" target="_blank" class="trailer-btn" style="margin-bottom:5px;">🎬 Watch Trailer</a>', unsafe_allow_html=True)
                st.markdown(f'<a href="{asset["imdb"]}" target="_blank" class="trailer-btn" style="background:#f5c518; color:black !important; border:none;">⭐ Read IMDb Reviews</a>', unsafe_allow_html=True)
            # Buttons
            is_in_list = m['title'] in st.session_state.watchlist
            m_id = m.get('id') or m.get('movie_id')
            st.button("✅ Stored" if is_in_list else "➕ List", key=f"btn_{header}_{idx}_{m_id}", on_click=handle_watchlist, args=(m['title'],), disabled=is_in_list, use_container_width=True)
# --- Main Layout ---
st.title("RMDb: Next-Gen Movie Guide 🎬")
# Tabs
tab_home, tab_discover, tab_watchlist = st.tabs(["Home 🏠", "Discover 🔍", "Watchlist 📝"])
# --- TAB 1: HOME ---
with tab_home:
    # --- NEW FEATURE: Global Fuzzy Search ---
    search_q = st.text_input("🔍 Search for any movie")
    
    if search_q:
        matches = difflib.get_close_matches(search_q, movies['title'].tolist(), n=5, cutoff=0.3)
        if matches:
            st.markdown(f"<div class='section-header'>Search Results for '{search_q}'</div>", unsafe_allow_html=True)
            search_results = movies[movies['title'].isin(matches)].to_dict('records')
            display_movie_row("search", search_results, "US") # Always US for global search for simplicity
        else:
            st.info("No close matches found. Try another movie!")
    
    st.markdown("---")
    
    target_country = list(data['country_map'].keys())[0]
    cc = data['country_map'].get('India', 'US')
    
    # 1. Trending
    trending = fetch_trending_movies()
    display_movie_row("Trending This Week 🔥", trending, cc)
    
    # 2. Award Winning (Top Rated)
    display_movie_row("Award Winning Movies 🏆", fetch_top_rated(), cc)
    
    # 3. Good Laugh (Comedy)
    display_movie_row("Need a Good Laugh?", fetch_by_genre("35"), cc)
    
    # NEW CATEGORY 1: Book to Movie
    display_movie_row("From Book to Movie 📖", fetch_books_to_movies(), cc)
    
    # NEW CATEGORY 2: Animation
    display_movie_row("Animation for All Ages", fetch_animation(), cc)
    
    # 4. Boredom Busters (Action/Adventure)
    display_movie_row("Boredom Busters 💣", fetch_by_genre("28,12"), cc)
    
    # REMOVED "Top Rated of All Time" as requested
    
    # 6. Hidden Gems
    display_movie_row("Hidden Gems 💎", fetch_hidden_gems(), cc)
    
    # 7. Date Night
    display_movie_row("Perfect for Date Night 💕", fetch_date_night(), cc)
# --- TAB 2: DISCOVER ---
with tab_discover:
    c1, c2 = st.columns([1, 3])
    
    with c1: # Filters Sidebar
        st.subheader("Preferences")
        target_country = st.selectbox("Country 🌍", list(data['country_map'].keys()))
        country_code = data['country_map'][target_country]
        
        st.markdown("---")
        sentiment = st.selectbox("Mood / Vibe 🎭", list(MOODS.keys()))
        
        sel_movies = st.multiselect("Liked Movies ❤️", movies['title'].values)
        sel_genres = st.multiselect("Genres 🏷️", data['genres_list'])
        sel_actors = st.multiselect("Actors 🌟", data['actors_list'])
        sel_directors = st.multiselect("Directors 🎬", data['directors_list'])
        
        # --- NEW LOGIC: Clear results if filters are effectively empty ---
        # Note: We check if all inputs that affect recommendation are empty/default
        if not sel_movies and not sel_genres and not sel_actors and not sel_directors and sentiment == "Select a Mood":
            st.session_state.last_recs = None
        advanced_mode = st.toggle("Advanced Filters 🧪")
        
        sort_option = "Best Match"
        if advanced_mode:
            sort_option = st.selectbox("Sort By", ["Best Match", "Highest Rated", "Hidden Gems 💎", "Shortest Runtime ⏱️"])
            actor_chem = st.toggle("Actor Chemistry Boost", value=True)
        
        if st.button("🚀 Recommend", type="primary", use_container_width=True):
            with st.spinner("Analyzing cinematic universe..."):
                # Algorithm
                user_vec = np.zeros((1, tfidf_matrix.shape[1]))
                
                # 1. Movie Vectors
                if sel_movies:
                    indices = movies[movies['title'].isin(sel_movies)].index
                    for i in indices: user_vec += np.asarray(tfidf_matrix[i].todense())
                
                # 2. Metadata Vectors
                meta_terms = sel_genres + sel_actors + sel_directors
                if sentiment != "Select a Mood":
                    meta_terms += MOODS[sentiment]
                
                if meta_terms:
                    user_vec += np.asarray(tfidf.transform([" ".join(meta_terms).lower()]).todense()) * 2.5
                
                # Cosine Similarity
                sim_scores = cosine_similarity(user_vec, tfidf_matrix).flatten()
                
                # Boosts
                if advanced_mode and actor_chem and len(sel_actors) > 1:
                    for idx, row in movies.iterrows():
                        if set(sel_actors).issubset(set(row['cast'])): sim_scores[idx] += 0.5
                # DataFrame Construction
                df_res = movies.copy()
                df_res['score'] = sim_scores
                
                # Filter out liked movies
                df_res = df_res[~df_res['title'].isin(sel_movies)]
                df_res = df_res[df_res['score'] > 0.1]
                
                # Sorting
                if sort_option == "Highest Rated":
                    df_res = df_res.sort_values(by='vote_average', ascending=False)
                elif sort_option == "Hidden Gems 💎":
                    df_res = df_res[(df_res['vote_average'] > 7.0) & (df_res['vote_count'] < 3000)]
                    df_res = df_res.sort_values(by='vote_average', ascending=False)
                elif sort_option == "Shortest Runtime ⏱️":
                    if 'runtime' in df_res.columns: df_res = df_res.sort_values(by='runtime', ascending=True)
                    else: df_res = df_res.sort_values(by='score', ascending=False)
                else:
                    df_res = df_res.sort_values(by='score', ascending=False)
                
                st.session_state.last_recs = df_res.head(10)
                st.session_state.current_meta = meta_terms
    with c2: # Results Area
        if st.session_state.last_recs is not None and not st.session_state.last_recs.empty:
            st.subheader(f"Results ({len(st.session_state.last_recs)})")
            
            batch_data = st.session_state.last_recs
            with ThreadPoolExecutor() as ex:
                results_assets = list(ex.map(lambda x: fetch_movie_details(x[0], x[1], country_code), zip(batch_data['movie_id'], batch_data['title'])))
            
            for i, (idx, row) in enumerate(batch_data.iterrows()):
                asset = results_assets[i]
                with st.container():
                    st.markdown('<div class="movie-card">', unsafe_allow_html=True)
                    col_img, col_info = st.columns([1, 4])
                    
                    with col_img: st.image(asset['poster'], use_container_width=True)
                    with col_info:
                        st.markdown(f"<div class='movie-title'>{row['title']}</div>", unsafe_allow_html=True)
                        st.markdown(f"**Year:** {row['year']} | **Rating:** ⭐ {row['vote_average']}/10")
                        if 'score' in row: st.markdown(f"<div class='match-score'>Match: {int(row['score']*100)}%</div>", unsafe_allow_html=True)
                        
                        # --- NEW FEATURE: Smart Explanations ---
                        if 'current_meta' in st.session_state and st.session_state.current_meta:
                            overlap = [t for t in st.session_state.current_meta if t.lower() in row['tags'].lower()]
                            if overlap:
                                st.markdown(f"<div class='smart-badge'>💡 Shares: {', '.join(overlap[:3])}</div>", unsafe_allow_html=True)
                        
                        st.write(row['overview'][:200] + "...")
                        
                        if asset['providers']:
                            links_html = "".join([f'<a href="{p["url"]}" target="_blank"><img src="{p["logo"]}" class="ott-icon" title="{p["name"]}"></a>' for p in asset['providers']])
                            st.markdown(f"<div class='ott-container'>{links_html}</div>", unsafe_allow_html=True)
                        else: st.markdown("<div class='ott-container' style='opacity:0;'>.</div>", unsafe_allow_html=True)
                        ac1, ac2 = st.columns(2)
                        with ac1: st.link_button("▶️ Watch Trailer", asset['trailer'], use_container_width=True)
                        with ac2:
                            is_in_wl = row['title'] in st.session_state.watchlist
                            st.button("✅ Stored" if is_in_wl else "➕ Watchlist", key=f"add_{row['movie_id']}", on_click=handle_watchlist, args=(row['title'],), disabled=is_in_wl, use_container_width=True)
                        # Added IMDb link in Discover too
                        st.link_button("⭐ IMDb Review", asset['imdb'], use_container_width=True)
                    st.markdown('</div>', unsafe_allow_html=True)
        elif st.session_state.last_recs is not None and st.session_state.last_recs.empty:
             st.info("No matches found. Try broadening your filters!")
        else:
            st.info("👈 Select your preferences to get started!")
# --- TAB 3: WATCHLIST ---
with tab_watchlist:
    st.header("My Watchlist 📥")
    
    if st.session_state.watchlist:
        # 1. Movie List (First)
        st.subheader("Stored Movies")
        for idx, title in enumerate(st.session_state.watchlist):
            c1, c2 = st.columns([12, 1])
            with c1: st.markdown(f"**{idx+1}.** {title}")
            with c2: 
                if st.button("❌", key=f"del_{idx}"):
                    st.session_state.watchlist.remove(title)
                    st.rerun()
        
        st.markdown("---")
        
        # 2. Taste DNA (Below)
        st.subheader("Your Taste Identity 🧬")
        
        wl_movies = movies[movies['title'].isin(st.session_state.watchlist)]
        all_genres = [g for sublist in wl_movies['genres'] for g in sublist]
        
        # Archetype Logic
        if all_genres:
            top_genre = pd.Series(all_genres).value_counts().idxmax()
            archetypes = {
                "Action": "The Adrenaline Seeker 💥",
                "Science Fiction": "The Visionary Voyager 🚀",
                "Comedy": "The Joyful Critic 😂",
                "Drama": "The Soul Explorer 🎭",
                "Horror": "The Fearless Watcher 👻",
                "Animation": "The Imagination Master 🎨",
                "Romance": "The Eternal Romantic ❤️"
            }
            archetype = archetypes.get(top_genre, "The Movie Enthusiast 🎬")
            
            st.markdown(f"<div class='archetype-title'>{archetype}</div>", unsafe_allow_html=True)
            st.info(f"You have a strong affinity for **{top_genre}**. This is how your taste breakdown looks:")
            
            st.markdown("<div class='dna-card'>", unsafe_allow_html=True)
            counts = pd.Series(all_genres).value_counts(normalize=True).head(5)
            for genre, percent in counts.items():
                st.markdown(f"""
                    <div class='dna-item'>
                        <div class='dna-label'>{genre} <span class='dna-percent'>{int(percent*100)}%</span></div>
                    </div>
                """, unsafe_allow_html=True)
                st.progress(percent)
            
            st.markdown("</div>", unsafe_allow_html=True)
    else:
        st.write("Your watchlist is currently empty. Add some movies to see your Taste DNA!")
