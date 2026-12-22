"""Shared, dependency-free operating configuration validation."""
import math


def configuration(rate=1., years=20, alpha=True, geothermal=True, mode='00'):
    if isinstance(rate,bool):raise ValueError('Invalid rate')
    rate=float(rate)
    if not math.isfinite(rate) or not .2<=rate<=3 or abs(rate*10-round(rate*10))>1e-8:raise ValueError('Rate must be 0.2–3 Mt/year in 0.1 steps')
    if type(years) is not int or years not in (5,10,20,25,30,35,40):raise ValueError('Unsupported Alpha duration')
    if type(alpha) is not bool or type(geothermal) is not bool or mode not in ('00','10','01','11'):raise ValueError('Invalid operating switches')
    return dict(rate=round(rate,1),years=years,alpha=alpha,geothermal=geothermal,mode=mode)


def key(config):
    return f"a{int(config['alpha'])}-r{config['rate']:.1f}-d{config['years']}-b{config['mode']}-g{int(config['geothermal'])}".replace('.','p')
