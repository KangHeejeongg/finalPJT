package com.ssafy.backend;

import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.client.RestTemplate;

@RestController
public class TestController {

    @GetMapping("/test-ai")
    public String testAI() {
        RestTemplate restTemplate = new RestTemplate();
        String fastapiUrl = "https://wizn9gt21ymqia-64410d6c-8000.proxy.runpod.net/health";
        return restTemplate.getForObject(fastapiUrl, String.class);
    }
}